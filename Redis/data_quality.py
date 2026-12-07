from Redis.redis_connection import r
from Redis.patient_manager import patient_key

# LIMITS mirror the Cassandra module and the cleaning notebooks expected ranges:
# respiratory_rate 4-70, temperature 25-45, others unchanged.
LIMITS = {
    "heart_rate": (20, 250),
    "respiratory_rate": (4, 70),
    "spo2": (50, 100),
    "temperature": (25, 45),
    "systolic_bp": (40, 300),
}

# Confidence = 1.0 minus a penalty for each missing or invalid vital.
PENALTY_PER_PROBLEM = 0.2


def validate_measurements(patient_id):

    key = patient_key(patient_id)
    data = r.hgetall(key)

    valid = []
    invalid = []
    missing = []

    for field, (low, high) in LIMITS.items():

        raw = data.get(field)

        if raw is None or raw == "":
            missing.append(field)
            continue

        try:
            value = float(raw)
        except (TypeError, ValueError):
            invalid.append(field)
            continue

        if low <= value <= high:
            valid.append(field)
        else:
            invalid.append(field)

    expected = len(LIMITS)

    completeness = round(
        (expected - len(missing)) / expected * 100, 1
    )

    validity = round(
        len(valid) / expected * 100, 1
    )

    # Confidence score (0 to 1) shown on the dashboard.
    problems = len(missing) + len(invalid)
    confidence = round(max(0.0, 1.0 - PENALTY_PER_PROBLEM * problems), 2)

    # Quality label used in the common event format.
    if invalid:
        quality = "invalid"      # at least one impossible value
    elif missing:
        quality = "partial"      # nothing wrong, but some vitals missing
    else:
        quality = "ok"

    result = {
        "data_completeness_pct": completeness,
        "data_validity_pct": validity,
        "valid_count": len(valid),
        "missing_fields": ",".join(missing),
        "invalid_fields": ",".join(invalid),
        "confidence": confidence,
        "quality": quality,
    }

    r.hset(key, mapping=result)

    return result