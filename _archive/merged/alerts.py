from datetime import datetime

from Redis.redis_connection import r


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


def create_alert(patient_id, mews_score, severity, reasons, score_type="FULL"):
    """Create the alert in Redis and return its id.

    reasons: list of strings.
    The Redis hash keeps a text version of the reasons, so the existing
    dashboards keep working (they look for "(PARTIAL score:" in it).
    """

    alert_id = str(r.incr("alert_counter"))

    key = f"alert:{alert_id}"

    reason_text = ", ".join(reasons)
    # Score type is stored in the hash field 'score_type', not in the reason

    with r.pipeline(transaction=True) as pipe:
        pipe.hset(key, mapping={
            "alert_id": alert_id,
            "patient_id": str(patient_id),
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


def build_alert_doc(alert_id, event, reasons):
    """Build the MongoDB alert document from the common event.

    The same alert_id as in Redis is kept, so Ack can update both.
    """

    return {
        "alert_id": int(alert_id),
        "patient_id": event["patient_id"],
        "ts": datetime.fromisoformat(event["ts"]),
        "level": event["level"],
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
    r.hset(key, "acknowledged_at", datetime.utcnow().isoformat())
    r.expire(key, ACK_TTL_SECONDS)  # 24h TTL; long-term history in MongoDB

    r.srem("active_alerts", str(alert_id))

    print(f"Alert {alert_id} acknowledged!")

    # TODO MongoDB: update alert status and insert a nurse_action

    return True