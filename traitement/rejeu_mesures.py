"""Rejeu des mesures et point d'entree en ligne de commande.

Usage:
    python -m traitement.rejeu_mesures --reset
    python -m traitement.rejeu_mesures --speed 0 --max-events 5000
"""

import argparse
import time

import pandas as pd

import configuration
from metier.format_evenement import build_event
from metier.qualite_donnees import validate_measurements
from metier.score_mews import calculate_adapted_mews
from stockage.redis_etat_courant import (
    alert_reason,
    build_alert_doc,
    check_connection,
    create_alert,
    get_active_alerts,
    get_patient,
    load_patients,
    r,
    reset_redis,
    top_risk_patients,
    update_patient_vitals,
)


ALERT_DEDUP_KEY = "replay_alert_dedup"

# Severity order used to decide whether a patient got worse
SEVERITY = configuration.SEVERITY


def load_events(path):
    df = pd.read_csv(
        path,
        usecols=[
            configuration.CSV_ID_COLUMN,
            "offset_min",
            "hr",
            "rr",
            "spo2",
            "temp",
            "sbp",
        ],
    )
    df = df.rename(columns={
        configuration.CSV_ID_COLUMN: "patientunitstayid",
        "offset_min": "offset",
        "hr": "heart_rate",
        "rr": "respiratory_rate",
        "temp": "temperature",
        "sbp": "systolic_bp",
    })
    return df.sort_values(["offset", "patientunitstayid"]).reset_index(drop=True)


def replay(
    vitals_path=configuration.VITALS_CSV,
    speed=configuration.REPLAY_SPEED,
    max_events=None,
):

    if not check_connection():
        return

    events = load_events(vitals_path)

    if max_events is not None:
        events = events.head(max_events)

    previous_offset = None
    previous_alert_state = {}

    created_count = 0
    skipped_count = 0

    print(f"Replaying {len(events)} events...")

    for row in events.itertuples(index=False):

        offset = int(row.offset)

        if previous_offset is not None and speed > 0:
            elapsed = max(0, offset - previous_offset)
            time.sleep(elapsed * 60 / speed)

        previous_offset = offset

        patientunitstayid = str(row.patientunitstayid)

        values = {
            "temperature": row.temperature,
            "spo2": row.spo2,
            "heart_rate": row.heart_rate,
            "respiratory_rate": row.respiratory_rate,
            "systolic_bp": row.systolic_bp,
        }

        # 1. Update patient measurements.
        update_patient_vitals(patientunitstayid, values, offset)

        # 2. Validate measurements (completeness, validity, confidence).
        validate_measurements(patientunitstayid)

        # 3. Calculate FULL or PARTIAL score.
        result = calculate_adapted_mews(patientunitstayid)

        # 4. Ignore unusable scores.
        if result.get("score_usable") != "true":
            continue

        level = result["risk_level"]
        score_type = result["score_type"]

        # 5. Only alert for MEDIUM, HIGH or CRITICAL scores.
        if level in ("MEDIUM", "HIGH", "CRITICAL"):

            # Avoid repeated alerts for an unchanged state
            # during this replay session.
            if SEVERITY[level] > previous_alert_state.get(patientunitstayid, 0):

                # Stable fingerprint for this exact event and score.
                fingerprint = (
                    f"{patientunitstayid}|{offset}|{level}|"
                    f"{score_type}|{result['adapted_mews_score']}"
                )

                # Check whether this event already created an alert.
                if r.sismember(ALERT_DEDUP_KEY, fingerprint):
                    skipped_count += 1

                else:
                    patient_data = get_patient(patientunitstayid)

                    # Common event: same format for all databases.
                    event = build_event(patientunitstayid, offset, patient_data)

                    # List of reasons (array in MongoDB).
                    reasons = alert_reason(patient_data)

                    alert_id = create_alert(
                        patientunitstayid,
                        result["adapted_mews_score"],
                        level,
                        reasons,
                        score_type,
                    )

                    # Document ready for MongoDB (same alert_id as Redis).
                    build_alert_doc(alert_id, event, reasons)

                    # Remember this event permanently in Redis.
                    r.sadd(ALERT_DEDUP_KEY, fingerprint)

                    created_count += 1

        # Remember the highest level already alerted; reset when back to NORMAL/LOW
        if level in SEVERITY:
            previous_alert_state[patientunitstayid] = max(
                SEVERITY[level], previous_alert_state.get(patientunitstayid, 0)
            )
        else:
            previous_alert_state[patientunitstayid] = 0

    print("Replay finished!")
    print(f"New alerts created: {created_count}")
    print(f"Duplicate alerts skipped: {skipped_count}")


def print_top_risk(number=10):

    patients = top_risk_patients(number)

    print("\n========== TOP RISK PATIENTS ==========")

    if not patients:
        print("No patients in the risk ranking.")
        return []

    for patient in patients:

        print("--------------------------------------")
        print(f"Patient ID:        {patient['patientunitstayid']}")
        print(f"Raw score:         {patient.get('adapted_mews_score', 'N/A')}")
        print(f"Normalized score:  {patient.get('normalized_risk_score', 'N/A')}")
        print(f"Risk level:        {patient.get('risk_level', 'UNKNOWN')}")
        print(f"Score type:        {patient.get('score_type', 'UNKNOWN')}")
        print(f"Ranking score:     {patient['ranking_score']:.2f}")

    print("--------------------------------------")

    return patients


def print_alerts():

    alerts = get_active_alerts()

    print("\n========== ACTIVE ALERTS ==========")

    if not alerts:
        print("No active alerts.")
        return []

    for alert in alerts:

        print("--------------------------------------")
        print(f"Alert ID:       {alert.get('alert_id', 'N/A')}")
        print(f"Patient ID:     {alert.get('patientunitstayid', 'N/A')}")
        print(f"Raw score:      {alert.get('mews', 'N/A')}")
        print(f"Risk level:     {alert.get('severity', 'N/A')}")
        print(f"Score type:     {alert.get('score_type', 'UNKNOWN')}")
        print(f"Reason:         {alert.get('reason', '')}")

    print("--------------------------------------")

    return alerts


def main():

    parser = argparse.ArgumentParser(description="HealthTwin - rejeu des mesures")

    parser.add_argument("--patients", default=configuration.PATIENTS_CSV)
    parser.add_argument("--vitals", default=configuration.VITALS_CSV)
    parser.add_argument("--speed", type=float, default=configuration.REPLAY_SPEED)
    parser.add_argument("--max-events", type=int, default=None)
    parser.add_argument("--reset", action="store_true")

    args = parser.parse_args()

    if not check_connection():
        return

    if args.reset:
        reset_redis()

    # Stays that have vitals (the 177 stays also stored in Cassandra)
    ids = set(
        pd.read_csv(
            args.vitals,
            usecols=[configuration.CSV_ID_COLUMN],
        )[configuration.CSV_ID_COLUMN].astype(str)
    )

    # Load patient information (only those stays)
    load_patients(args.patients, only_ids=ids)

    # Simulate incoming measurements
    replay(args.vitals, args.speed, args.max_events)

    # Display results
    print_top_risk()
    print_alerts()


if __name__ == "__main__":
    main()
