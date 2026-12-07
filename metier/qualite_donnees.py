import configuration
from stockage.redis_etat_courant import r, patient_key


def evaluate_measurements(measurements):
    """Evaluate completeness, validity and confidence (no database access)."""

    valid = []
    invalid = []
    missing = []

    for field, (low, high) in configuration.LIMITS.items():

        raw = measurements.get(field)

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

    expected = len(configuration.LIMITS)

    completeness = round(
        (expected - len(missing)) / expected * 100, 1
    )

    validity = round(
        len(valid) / expected * 100, 1
    )

    problems = len(missing) + len(invalid)
    confidence = round(
        max(
            0.0,
            1.0 - configuration.QUALITY_PENALTY_PER_PROBLEM * problems,
        ),
        2,
    )

    if invalid:
        quality = "invalid"
    elif missing:
        quality = "partial"
    else:
        quality = "ok"

    return {
        "data_completeness_pct": completeness,
        "data_validity_pct": validity,
        "valid_count": len(valid),
        "missing_fields": ",".join(missing),
        "invalid_fields": ",".join(invalid),
        "confidence": confidence,
        "quality": quality,
    }


def validate_measurements(patientunitstayid):

    key = patient_key(patientunitstayid)
    result = evaluate_measurements(r.hgetall(key))
    r.hset(key, mapping=result)

    return result
