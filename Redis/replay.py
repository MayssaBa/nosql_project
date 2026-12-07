import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import argparse
import time
import pandas as pd

from Redis.redis_connection import check_connection, r
from Redis.patient_manager import update_patient_vitals
from Redis.data_quality import validate_measurements
from Redis.mews import calculate_adapted_mews
from Redis.alerts import create_alert, alert_reason, build_alert_doc
from Redis.event import build_event



ALERT_DEDUP_KEY = "replay_alert_dedup"

# Severity order used to decide whether a patient got worse
SEVERITY = {"MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}

def load_events(path):
    df = pd.read_csv(path, usecols=["patient_id", "offset_min", "hr", "rr", "spo2", "temp", "sbp"])
    df = df.rename(columns={
        "offset_min": "offset",
        "hr": "heart_rate",
        "rr": "respiratory_rate",
        "temp": "temperature",
        "sbp": "systolic_bp",
    })
    return df.sort_values(["offset", "patient_id"]).reset_index(drop=True)


def replay(vitals_path, speed=60, max_events=None):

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
            continue

        level = result["risk_level"]
        score_type = result["score_type"]

        current_state = (level, score_type)

        # 5. Only alert for MEDIUM, HIGH or CRITICAL scores.
        if level in ("MEDIUM", "HIGH", "CRITICAL"):

            # Avoid repeated alerts for an unchanged state
            # during this replay session.
            if SEVERITY[level] > previous_alert_state.get(patient_id, 0):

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

        # Remember the highest level already alerted; reset when back to NORMAL/LOW
        if level in SEVERITY:
            previous_alert_state[patient_id] = max(
                SEVERITY[level], previous_alert_state.get(patient_id, 0)
            )
        else:
            previous_alert_state[patient_id] = 0

    print("Replay finished!")
    print(f"New alerts created: {created_count}")
    print(f"Duplicate alerts skipped: {skipped_count}")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--vitals",
        default="imports/redis/vitals_clean.csv"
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
        args.vitals,
        args.speed,
        args.max_events
    )