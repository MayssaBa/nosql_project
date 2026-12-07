import csv
import math
import socket
from datetime import datetime, timezone

import redis

import configuration


REDIS_CONNECT_TIMEOUT_SECONDS = 3


r = redis.Redis(
    host=configuration.REDIS_HOST,
    port=configuration.REDIS_PORT,
    db=configuration.REDIS_DB,
    decode_responses=True,
    socket_connect_timeout=3,
    socket_timeout=5,
)


def patient_key(patientunitstayid):
    return f"patient:{patientunitstayid}"


def check_connection():
    try:
        with socket.create_connection(
            (configuration.REDIS_HOST, configuration.REDIS_PORT),
            timeout=REDIS_CONNECT_TIMEOUT_SECONDS,
        ):
            pass
        r.ping()
        print("Connected to Redis successfully!")
        return True

    except (redis.RedisError, OSError):
        print("Cannot connect to Redis!")
        return False


def reset_redis():
    """Reset all patient data, alerts, and ranking from Redis."""
    for key in r.scan_iter("patient:*"):
        r.delete(key)
    for key in r.scan_iter("alert:*"):
        r.delete(key)

    r.delete("patient_risk", "active_alerts", "alert_counter", "replay_alert_dedup")

    print("Redis project data reset!")


def load_patients(path=configuration.PATIENTS_CSV, only_ids=None):
    """Create one Hash patient:{id} per ICU stay (demographics only).

    only_ids: optional set of stay ids (strings). If given, other stays are
    skipped, so Redis holds the same stays as Cassandra.
    """

    count = 0

    with open(path, "r", encoding="utf-8") as file:

        reader = csv.DictReader(file)

        for patient in reader:

            patientunitstayid = patient["patientunitstayid"]

            if only_ids is not None and patientunitstayid not in only_ids:
                continue

            patient_data = {
                "patientunitstayid": patientunitstayid,
                "gender": patient.get("gender", ""),
                "age": patient.get("age", ""),
                "hospitalid": patient.get("hospitalid", ""),
                "wardid": patient.get("wardid", ""),
                "unittype": patient.get("unittype", ""),
                "apacheadmissiondx": patient.get("apacheadmissiondx", ""),
            }

            patient_data = {
                k: v for k, v in patient_data.items()
                if v is not None and str(v).strip() != ""
            }

            r.hset(patient_key(patientunitstayid), mapping=patient_data)

            count += 1

    print(f"{count} patients loaded into Redis!")


def update_patient_vitals(patientunitstayid, values, offset):

    key = patient_key(patientunitstayid)

    measurements = {}

    for field, value in values.items():

        if value is None:
            continue

        try:
            if math.isnan(float(value)):
                continue
        except (TypeError, ValueError):
            continue

        measurements[field] = str(value)

    if measurements:
        measurements["last_update_offset"] = str(offset)

        r.hset(key, mapping=measurements)

    return r.hgetall(key)


def get_patient(patientunitstayid):

    return r.hgetall(patient_key(patientunitstayid))


def alert_reason(patient):
    """Return the reasons as a LIST (MongoDB stores them as an array)."""

    reasons = []

    try:
        if float(patient.get("temperature", 0)) >= 38.5:
            reasons.append("High temperature")
    except (ValueError, TypeError):
        pass

    try:
        if float(patient.get("heart_rate", 0)) > 100:
            reasons.append("High heart rate")
    except (ValueError, TypeError):
        pass

    try:
        if float(patient.get("respiratory_rate", 0)) > 20:
            reasons.append("Rapid respiration")
    except (ValueError, TypeError):
        pass

    try:
        if float(patient.get("spo2", 100)) < 92:
            reasons.append("Low oxygen saturation")
    except (ValueError, TypeError):
        pass

    try:
        if float(patient.get("systolic_bp", 120)) < 100:
            reasons.append("Low systolic blood pressure")
    except (ValueError, TypeError):
        pass

    return reasons if reasons else ["Elevated MEWS score"]


def next_alert_id():
    return str(r.incr("alert_counter"))


def create_alert(
    patientunitstayid,
    mews_score,
    severity,
    reasons,
    score_type="FULL",
    alert_id=None,
):
    """Create the alert in Redis and return its id.

    reasons: list of strings.
    """

    if alert_id is None:
        alert_id = next_alert_id()
    else:
        alert_id = str(alert_id)
        current = int(r.get("alert_counter") or 0)
        if int(alert_id) > current:
            r.set("alert_counter", int(alert_id))

    key = f"alert:{alert_id}"

    reason_text = ", ".join(reasons)

    with r.pipeline(transaction=True) as pipe:
        pipe.hset(key, mapping={
            "alert_id": alert_id,
            "patientunitstayid": str(patientunitstayid),
            "mews": str(mews_score),
            "severity": severity,
            "reason": reason_text,
            "score_type": score_type,
            "acknowledged": "false"
        })
        pipe.sadd("active_alerts", alert_id)
        pipe.execute()

    print(f"Alert created: {alert_id}")

    return alert_id


def build_alert_doc(
    alert_id,
    event,
    reasons,
    analysis_ref=None,
    window_start=None,
    rule_version="MEWS_v1",
    alert_type="MEWS",
):
    """Build the MongoDB alert document from the common event.

    The same alert_id as in Redis is kept, so Ack can update both.
    """

    if window_start is None:
        window_start = event["offset"]

    return {
        "alert_id": int(alert_id),
        "patientunitstayid": event["patientunitstayid"],
        "type": alert_type,
        "window_start": int(window_start),
        "rule_version": rule_version,
        "analysis_ref": analysis_ref,
        "ts": datetime.fromisoformat(event["ts"]),
        "level": event["level"],
        "priority": event["level"],
        "mews": event["mews"],
        "score_type": event["score_type"],
        "reasons": reasons,
        "vitals_snapshot": {
            k: event[k]
            for k in ("hr", "rr", "spo2", "sbp", "temp",
                      "confidence", "quality")
        },
        "status": "OPEN",
        "acked_by": None,
        "acked_at": None,
    }


def get_active_alerts():

    alert_ids = r.smembers("active_alerts")

    alerts = []

    for alert_id in sorted(alert_ids, key=int):

        alert = r.hgetall(f"alert:{alert_id}")

        if alert:
            alerts.append(alert)

    return alerts


def acknowledge_alert(alert_id):

    key = f"alert:{alert_id}"

    if not r.exists(key):
        print("Alert does not exist!")
        return False

    r.hset(key, "acknowledged", "true")
    r.hset(key, "acknowledged_at", datetime.now(timezone.utc).isoformat())
    r.expire(key, configuration.ACK_TTL_SECONDS)

    r.srem("active_alerts", str(alert_id))

    print(f"Alert {alert_id} acknowledged!")

    return True


def top_risk_patients(number=10):
    """Return the N riskiest patients, highest normalized score first."""

    ranked = r.zrevrange("patient_risk", 0, number - 1, withscores=True)

    patients = []

    for patientunitstayid, ranking_score in ranked:
        patient = r.hgetall(patient_key(patientunitstayid))
        patients.append(
            {
                "patientunitstayid": patientunitstayid,
                "ranking_score": ranking_score,
                **patient,
            }
        )

    return patients


def patients_at_high_risk():
    """Return the stay ids with a normalized risk score of 5 or more."""

    return r.zrangebyscore("patient_risk", 5, "+inf")


def alert_severity_counts():
    """Count active alerts per severity."""

    counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "NORMAL": 0}

    for alert_id in r.smembers("active_alerts"):
        alert = r.hgetall(f"alert:{alert_id}")
        if alert:
            severity = alert.get("severity", "NORMAL")
            counts[severity] = counts.get(severity, 0) + 1

    return counts
