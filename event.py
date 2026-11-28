"""Common event format for HealthTwin.

One JSON message per reading. The replay builds it once, then sends the
SAME event to Redis, Cassandra and MongoDB.

Example:
{
  "patient_id": 141168,          # patientunitstayid, same id everywhere
  "ts": "2026-01-01T01:35:00",   # SIM_START + observationoffset (minutes)
  "offset": 95,                  # original eICU offset, kept for reference
  "hr": 112, "rr": 24, "spo2": 93, "sbp": 98, "temp": 38.6,
  "mews": 6,                     # raw adapted MEWS (None if not usable)
  "normalized": 6.0,             # normalized score used for the ranking
  "level": "HIGH",
  "score_type": "FULL",          # FULL / PARTIAL / INCOMPLETE
  "quality": "ok",               # ok / partial / invalid
  "confidence": 1.0              # 0 to 1
}
"""

import json
from datetime import datetime, timedelta

# Fixed start date: eICU only gives offsets in minutes, so we create the
# simulated "now" ourselves. A constant keeps results identical on every PC.
SIM_START = datetime(2026, 1, 1, 0, 0, 0)

# Common field name -> field name in the Redis patient hash
VITAL_FIELDS = {
    "hr": "heart_rate",
    "rr": "respiratory_rate",
    "spo2": "spo2",
    "sbp": "systolic_bp",
    "temp": "temperature",
}


def _to_float(value):
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def offset_to_ts(offset):
    """Convert an eICU offset (minutes) to a simulated timestamp."""
    return (SIM_START + timedelta(minutes=int(offset))).isoformat()


def build_event(patient_id, offset, patient_hash):
    """Build the common event from the Redis patient hash.

    Call it AFTER update_patient_vitals, validate_measurements and
    calculate_adapted_mews, so the hash already holds score and quality.
    """
    event = {
        "patient_id": int(patient_id),
        "ts": offset_to_ts(offset),
        "offset": int(offset),
    }

    for short, long_name in VITAL_FIELDS.items():
        event[short] = _to_float(patient_hash.get(long_name))

    event["mews"] = _to_float(patient_hash.get("adapted_mews_score"))
    event["normalized"] = _to_float(patient_hash.get("normalized_risk_score"))
    event["level"] = patient_hash.get("risk_level", "UNKNOWN")
    event["score_type"] = patient_hash.get("score_type", "UNKNOWN")
    event["quality"] = patient_hash.get("quality", "unknown")
    event["confidence"] = _to_float(patient_hash.get("confidence"))

    return event


def event_to_json(event):
    return json.dumps(event)


if __name__ == "__main__":
    # Quick demo with a fake hash (no Redis needed).
    fake = {
        "heart_rate": "112", "respiratory_rate": "24", "spo2": "93",
        "systolic_bp": "98", "temperature": "38.6",
        "adapted_mews_score": "6", "normalized_risk_score": "6.0",
        "risk_level": "HIGH", "score_type": "FULL",
        "quality": "ok", "confidence": "1.0",
    }
    print(event_to_json(build_event(141168, 95, fake)))