
from redis_connection import r
from patient_manager import patient_key


LIMITS = {
    "heart_rate": (20, 250),
    "respiratory_rate": (4, 80),
    "spo2": (50, 100),
    "temperature": (30, 45),
    "systolic_bp": (40, 300),
}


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

    result = {
        "data_completeness_pct": completeness,
        "data_validity_pct": validity,
        "valid_count": len(valid),
        "missing_fields": ",".join(missing),
        "invalid_fields": ",".join(invalid),
    }

    r.hset(key, mapping=result)

    return result
