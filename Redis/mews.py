
from Redis.redis_connection import r
from Redis.patient_manager import patient_key
from Redis.data_quality import LIMITS


def calculate_adapted_mews(patient_id):
    key = patient_key(patient_id)
    data = r.hgetall(key)

    if not data:
        return {"error": "Patient not found"}

    # Keep the existing project scoring points.
    specifications = {
        "heart_rate": {
            "limits": (20, 250),
            "score": lambda x: (
                2 if x <= 40 else
                1 if x <= 50 else
                0 if x <= 100 else
                1 if x <= 110 else
                2 if x <= 129 else 3
            ),
        },
        "respiratory_rate": {
            "limits": (4, 80),
            "score": lambda x: (
                2 if x <= 8 else
                0 if x <= 14 else
                1 if x <= 20 else
                2 if x <= 29 else 3
            ),
        },
        "systolic_bp": {
            "limits": (40, 300),
            "score": lambda x: (
                3 if x <= 70 else
                2 if x <= 80 else
                1 if x <= 100 else
                0 if x < 200 else 2
            ),
        },
        "temperature": {
            "limits": (30, 45),
            "score": lambda x: (
                2 if x < 35 else
                0 if x < 38.5 else 2
            ),
        },
    }

    values = {}
    missing = []
    invalid = []
    raw_score = 0

    for field, config in specifications.items():
        raw_value = data.get(field)

        # A missing temperature is allowed for a PARTIAL score.
        if raw_value is None or raw_value == "":
            missing.append(field)
            continue

        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            invalid.append(field)
            continue

        low, high = config["limits"]

        if not low <= value <= high:
            invalid.append(field)
            continue

        values[field] = value
        raw_score += config["score"](value)

    required_without_temperature = {
        "heart_rate",
        "respiratory_rate",
        "systolic_bp",
    }

    available_fields = set(values)

    # The three non-temperature measurements must all be valid.
    base_measurements_available = (
        required_without_temperature.issubset(available_fields)
    )

    temperature_available = "temperature" in available_fields

    if invalid or not base_measurements_available:
        score_type = "INCOMPLETE"
        risk_level = "INCOMPLETE"
        normalized_score = None

    elif temperature_available:
        score_type = "FULL"
        normalized_score = float(raw_score)

        if raw_score == 0:
            risk_level = "NORMAL"
        elif raw_score <= 2:
            risk_level = "LOW"
        elif raw_score <= 4:
            risk_level = "MEDIUM"
        elif raw_score <= 6:
            risk_level = "HIGH"
        else:
            risk_level = "CRITICAL"

    else:
        score_type = "PARTIAL"

        # Maximum possible score:
        # FULL = 3 + 3 + 3 + 2 = 11
        # PARTIAL = 3 + 3 + 3 = 9
        normalized_score = raw_score * (11 / 9)

        if normalized_score == 0:
            risk_level = "NORMAL"
        elif normalized_score <= 2:
            risk_level = "LOW"
        elif normalized_score <= 4:
            risk_level = "MEDIUM"
        elif normalized_score <= 6:
            risk_level = "HIGH"
        else:
            risk_level = "CRITICAL"

    usable = score_type in ("FULL", "PARTIAL")

    result = {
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

    r.hset(key, mapping=result)

    if usable:
        r.zadd("patient_risk", {
            str(patient_id): normalized_score
        })
    else:
        r.zrem("patient_risk", str(patient_id))

    return result
