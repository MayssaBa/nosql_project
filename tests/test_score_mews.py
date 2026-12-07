from metier.score_mews import score_measurements


FULL = {
    "heart_rate": "115",
    "respiratory_rate": "24",
    "systolic_bp": "95",
    "temperature": "38.7",
    "spo2": "93",
}


def test_full_score_uses_configuration_bands():
    result = score_measurements(FULL)

    assert result["score_type"] == "FULL"
    assert result["adapted_mews_score"] == "7"
    assert result["normalized_risk_score"] == "7.0"
    assert result["risk_level"] == "CRITICAL"
    assert result["score_usable"] == "true"
    assert result["score_complete"] == "true"


def test_normal_patient():
    result = score_measurements(
        {
            "heart_rate": "80",
            "respiratory_rate": "14",
            "systolic_bp": "120",
            "temperature": "37",
            "spo2": "98",
        }
    )

    assert result["adapted_mews_score"] == "0"
    assert result["normalized_risk_score"] == "0.0"
    assert result["risk_level"] == "NORMAL"
    assert result["score_type"] == "FULL"


def test_partial_score_is_normalized_to_full_scale():
    result = score_measurements(
        {
            "heart_rate": "115",
            "respiratory_rate": "24",
            "systolic_bp": "95",
            "spo2": "93",
        }
    )

    assert result["score_type"] == "PARTIAL"
    assert result["adapted_mews_score"] == "5"
    assert result["normalized_risk_score"] == "6.11"
    assert result["risk_level"] == "CRITICAL"
    assert result["score_complete"] == "false"


def test_incomplete_when_base_measurement_is_missing():
    data = dict(FULL)
    del data["respiratory_rate"]

    result = score_measurements(data)

    assert result["score_type"] == "INCOMPLETE"
    assert result["risk_level"] == "INCOMPLETE"
    assert result["score_usable"] == "false"
    assert result["adapted_mews_score"] == ""
    assert result["normalized_risk_score"] == ""


def test_respiratory_rate_above_configuration_limit_is_invalid():
    result = score_measurements(dict(FULL, respiratory_rate="85"))

    assert result["score_type"] == "INCOMPLETE"
    assert "respiratory_rate" in result["score_invalid_fields"]


def test_low_temperature_accepted_by_configuration_limit():
    result = score_measurements(
        {
            "heart_rate": "80",
            "respiratory_rate": "14",
            "systolic_bp": "120",
            "temperature": "27",
            "spo2": "98",
        }
    )

    assert "temperature" not in result["score_invalid_fields"]
    assert result["score_type"] == "FULL"
    assert result["adapted_mews_score"] == "2"
    assert result["risk_level"] == "LOW"
