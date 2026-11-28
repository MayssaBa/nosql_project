
from redis_connection import r
from alerts import get_active_alerts
from patient_manager import get_patient


def show_top_risk(number=10):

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

        raw_score = patient.get("adapted_mews_score", "N/A")
        normalized_score = patient.get("normalized_risk_score", "N/A")
        risk_level = patient.get("risk_level", "UNKNOWN")
        score_type = patient.get("score_type", "UNKNOWN")

        print("--------------------------------------")
        print(f"Patient ID:        {patient_id}")
        print(f"Raw score:         {raw_score}")
        print(f"Normalized score:  {normalized_score}")
        print(f"Risk level:        {risk_level}")
        print(f"Score type:        {score_type}")
        print(f"Ranking score:     {ranking_score:.2f}")

    print("--------------------------------------")

    return patients


def show_alerts():

    alerts = get_active_alerts()

    print("\n========== ACTIVE ALERTS ==========")

    if not alerts:
        print("No active alerts.")
        return []

    for alert in alerts:

        reason = alert.get("reason", "")

        # The replay function adds this text to PARTIAL alerts.
        if "(PARTIAL score:" in reason:
            score_type = "PARTIAL"
        else:
            score_type = "FULL"

        print("--------------------------------------")
        print(f"Alert ID:       {alert.get('alert_id', 'N/A')}")
        print(f"Patient ID:     {alert.get('patient_id', 'N/A')}")
        print(f"Raw score:      {alert.get('mews', 'N/A')}")
        print(f"Risk level:     {alert.get('severity', 'N/A')}")
        print(f"Score type:     {score_type}")
        print(f"Reason:         {reason}")

    print("--------------------------------------")

    return alerts


def show_patient(patient_id):

    patient = get_patient(patient_id)

    print(f"\n========== PATIENT {patient_id} ==========")

    if not patient:
        print("Patient not found!")
        return None

    fields = [
        ("Patient ID", patient_id),
        ("Raw score", patient.get("adapted_mews_score", "N/A")),
        ("Normalized score", patient.get("normalized_risk_score", "N/A")),
        ("Risk level", patient.get("risk_level", "UNKNOWN")),
        ("Score type", patient.get("score_type", "UNKNOWN")),
        ("Score usable", patient.get("score_usable", "false")),
        ("Missing fields", patient.get("score_missing_fields", "")),
        ("Invalid fields", patient.get("score_invalid_fields", "")),
    ]

    for label, value in fields:
        print(f"{label}: {value}")

    return patient
