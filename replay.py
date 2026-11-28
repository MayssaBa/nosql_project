import argparse
import time
import pandas as pd

from redis_connection import check_connection, r
from patient_manager import update_patient_vitals
from data_quality import validate_measurements
from mews import calculate_adapted_mews
from alerts import create_alert, alert_reason, build_alert_doc
from event import build_event


PERIODIC_COLUMNS = {
    "patientunitstayid": "patient_id",
    "observationoffset": "offset",
    "temperature": "temperature",
    "sao2": "spo2",
    "heartrate": "heart_rate",
    "respiration": "respiratory_rate",
    "systemicsystolic": "invasive_systolic_bp",
}

APERIODIC_COLUMNS = {
    "patientunitstayid": "patient_id",
    "observationoffset": "offset",
    "noninvasivesystolic": "noninvasive_systolic_bp",
}

# Redis Set: remembers which replay events already created alerts.
ALERT_DEDUP_KEY = "replay_alert_dedup"


def load_events(periodic_path, aperiodic_path):

    periodic = pd.read_csv(
        periodic_path,
        usecols=list(PERIODIC_COLUMNS)
    )

    periodic = periodic.rename(columns=PERIODIC_COLUMNS)

    aperiodic = pd.read_csv(
        aperiodic_path,
        usecols=list(APERIODIC_COLUMNS)
    )

    aperiodic = aperiodic.rename(columns=APERIODIC_COLUMNS)

    events = pd.concat(
        [periodic, aperiodic],
        ignore_index=True,
        sort=False
    )

    events = events.sort_values(
        ["patient_id", "offset"],
        kind="stable"
    )

    events = events.groupby(
        ["patient_id", "offset"],
        as_index=False
    ).last()

    events["systolic_bp"] = (
        events["invasive_systolic_bp"].combine_first(
            events["noninvasive_systolic_bp"]
        )
    )

    columns = [
        "patient_id",
        "offset",
        "temperature",
        "spo2",
        "heart_rate",
        "respiratory_rate",
        "systolic_bp"
    ]

    return events[columns].sort_values(
        ["offset", "patient_id"],
        kind="stable"
    )


def replay(periodic_path, aperiodic_path, speed=60, max_events=None):

    if not check_connection():
        return

    events = load_events(periodic_path, aperiodic_path)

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

        patient_id = str(row.patient_id)

        values = {
            "temperature": row.temperature,
            "spo2": row.spo2,
            "heart_rate": row.heart_rate,
            "respiratory_rate": row.respiratory_rate,
            "systolic_bp": row.systolic_bp
        }

        # 1. Update patient measurements.
        update_patient_vitals(
            patient_id,
            values,
            offset
        )

        # 2. Validate measurements (completeness, validity, confidence).
        validate_measurements(patient_id)

        # 3. Calculate FULL or PARTIAL score.
        result = calculate_adapted_mews(patient_id)

        # 4. Ignore unusable scores.
        if result.get("score_usable") != "true":
            previous_alert_state.pop(patient_id, None)
            continue

        level = result["risk_level"]
        score_type = result["score_type"]

        current_state = (level, score_type)

        # 5. Only alert for MEDIUM, HIGH or CRITICAL scores.
        if level in ("MEDIUM", "HIGH", "CRITICAL"):

            # Avoid repeated alerts for an unchanged state
            # during this replay session.
            if previous_alert_state.get(patient_id) != current_state:

                # Stable fingerprint for this exact event and score.
                fingerprint = (
                    f"{patient_id}|{offset}|{level}|"
                    f"{score_type}|{result['adapted_mews_score']}"
                )

                # Check whether this event already created an alert.
                if r.sismember(ALERT_DEDUP_KEY, fingerprint):
                    skipped_count += 1

                else:
                    patient_data = r.hgetall(
                        f"patient:{patient_id}"
                    )

                    # Common event: same format for all databases.
                    event = build_event(patient_id, offset, patient_data)

                    # List of reasons (array in MongoDB).
                    reasons = alert_reason(patient_data)

                    alert_id = create_alert(
                        patient_id,
                        result["adapted_mews_score"],
                        level,
                        reasons,
                        score_type
                    )

                    # Document ready for MongoDB (same alert_id as Redis).
                    alert_doc = build_alert_doc(alert_id, event, reasons)

                    # TODO MongoDB: insert_alert(alert_doc)

                    # Remember this event permanently in Redis.
                    r.sadd(ALERT_DEDUP_KEY, fingerprint)

                    created_count += 1

        # 6. Remember the latest state during this session.
        previous_alert_state[patient_id] = current_state

    print("Replay finished!")
    print(f"New alerts created: {created_count}")
    print(f"Duplicate alerts skipped: {skipped_count}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--periodic",
        default="data/vitalPeriodic.csv"
    )

    parser.add_argument(
        "--aperiodic",
        default="data/vitalAperiodic.csv"
    )

    parser.add_argument(
        "--speed",
        type=float,
        default=60
    )

    parser.add_argument(
        "--max-events",
        type=int,
        default=None
    )

    args = parser.parse_args()

    replay(
        args.periodic,
        args.aperiodic,
        args.speed,
        args.max_events
    )