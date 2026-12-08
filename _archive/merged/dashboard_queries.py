from Redis.redis_connection import r
from Redis.alerts import get_active_alerts


def show_top_risk(number=10):
    """Print the N riskiest patients (Sorted Set: highest score first)."""

    patients = r.zrevrange(
        "patient_risk",
        0,
        number - 1,
        withscores=True
    )

    print("\n========== TOP RISK PATIENTS ==========")

    if not patients:
        print("No patients in the risk ranking.")
        return []

    for patient_id, ranking_score in patients:

        patient = r.hgetall(f"patient:{patient_id}")

        print("--------------------------------------")
        print(f"Patient ID:        {patient_id}")
        print(f"Raw score:         {patient.get('adapted_mews_score', 'N/A')}")
        print(f"Normalized score:  {patient.get('normalized_risk_score', 'N/A')}")
        print(f"Risk level:        {patient.get('risk_level', 'UNKNOWN')}")
        print(f"Score type:        {patient.get('score_type', 'UNKNOWN')}")
        print(f"Ranking score:     {ranking_score:.2f}")

    print("--------------------------------------")

    return patients


def show_alerts():
    """Print all active alerts (Set active_alerts + one Hash per alert)."""

    alerts = get_active_alerts()

    print("\n========== ACTIVE ALERTS ==========")

    if not alerts:
        print("No active alerts.")
        return []

    for alert in alerts:

        print("--------------------------------------")
        print(f"Alert ID:       {alert.get('alert_id', 'N/A')}")
        print(f"Patient ID:     {alert.get('patient_id', 'N/A')}")
        print(f"Raw score:      {alert.get('mews', 'N/A')}")
        print(f"Risk level:     {alert.get('severity', 'N/A')}")
        print(f"Score type:     {alert.get('score_type', 'UNKNOWN')}")
        print(f"Reason:         {alert.get('reason', '')}")

    print("--------------------------------------")

    return alerts