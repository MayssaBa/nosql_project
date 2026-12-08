import configuration
from stockage.redis_etat_courant import r, patient_key


REQUIRED_WITHOUT_TEMPERATURE = {
    "heart_rate",
    "respiratory_rate",
    "systolic_bp",
}


def _points(value, bands):
    for operator, threshold, points in bands:
        if operator == "any":
            return points
        if operator == "le" and value <= threshold:
            return points
        if operator == "lt" and value < threshold:
            return points
    return bands[-1][2]


def _risk_level(score):
    for upper, label in configuration.MEWS_RISK_BANDS:
        if upper is None or score <= upper:
            return label
    return configuration.MEWS_RISK_BANDS[-1][1]


def score_measurements(measurements):
    """Score one set of vitals with the adapted MEWS (no database access)."""

    values = {}
    missing = []
    invalid = []
    raw_score = 0

    for field, bands in configuration.MEWS_BANDS.items():

        raw_value = measurements.get(field)

        if raw_value is None or raw_value == "":
            missing.append(field)
            continue

        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            invalid.append(field)
            continue

        low, high = configuration.LIMITS[field]

        if not low <= value <= high:
            invalid.append(field)
            continue

        values[field] = value
        raw_score += _points(value, bands)

    available_fields = set(values)

    base_measurements_available = (
        REQUIRED_WITHOUT_TEMPERATURE.issubset(available_fields)
    )

    temperature_available = "temperature" in available_fields

    if invalid or not base_measurements_available:
        score_type = "INCOMPLETE"
        risk_level = "INCOMPLETE"
        normalized_score = None

    elif temperature_available:
        score_type = "FULL"
        normalized_score = float(raw_score)
        risk_level = _risk_level(normalized_score)

    else:
        score_type = "PARTIAL"
        normalized_score = raw_score * (
            configuration.MEWS_MAX_FULL / configuration.MEWS_MAX_PARTIAL
        )
        risk_level = _risk_level(normalized_score)

    usable = score_type in ("FULL", "PARTIAL")

    return {
        "adapted_mews_score": str(raw_score) if usable else "",
        "normalized_risk_score": (
            str(round(normalized_score, 2)) if usable else ""
        ),
        "risk_level": risk_level,
        "score_type": score_type,
        "score_usable": str(usable).lower(),
        "score_complete": str(score_type == "FULL").lower(),
        "score_missing_fields": ",".join(missing),
        "score_invalid_fields": ",".join(invalid),
        "score_inputs_count": len(values),
        "score_method": "adapted_4_parameter_project_score",
    }


def calculate_adapted_mews(patientunitstayid):

    key = patient_key(patientunitstayid)
    data = r.hgetall(key)

    if not data:
        return {"error": "Patient not found"}

    result = score_measurements(data)

    r.hset(key, mapping=result)

    if result["score_usable"] == "true":
        r.zadd(
            "patient_risk",
            {str(patientunitstayid): float(result["normalized_risk_score"])},
        )
    else:
        r.zrem("patient_risk", str(patientunitstayid))

    return result
