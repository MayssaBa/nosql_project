
from redis_connection import r


def alert_reason(patient):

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

    return ", ".join(reasons) if reasons else "Elevated MEWS score"


def create_alert(patient_id, mews_score, severity, reason):

    alert_id = str(r.incr("alert_counter"))

    key = f"alert:{alert_id}"

    r.hset(key, mapping={
        "alert_id": alert_id,
        "patient_id": str(patient_id),
        "mews": str(mews_score),
        "severity": severity,
        "reason": reason,
        "acknowledged": "false"
    })

    r.sadd("active_alerts", alert_id)

    print(f"Alert created: {alert_id}")

    return alert_id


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

    r.srem("active_alerts", str(alert_id))

    print(f"Alert {alert_id} acknowledged!")

    return True
