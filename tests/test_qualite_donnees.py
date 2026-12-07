from metier.qualite_donnees import evaluate_measurements


VALID = {
    "heart_rate": "80",
    "respiratory_rate": "14",
    "systolic_bp": "120",
    "temperature": "37",
    "spo2": "98",
}


def test_all_valid():
    result = evaluate_measurements(VALID)

    assert result["quality"] == "ok"
    assert result["data_completeness_pct"] == 100.0
    assert result["data_validity_pct"] == 100.0
    assert result["valid_count"] == 5
    assert result["confidence"] == 1.0
    assert result["missing_fields"] == ""
    assert result["invalid_fields"] == ""


def test_missing_temperature_is_partial():
    data = dict(VALID)
    del data["temperature"]

    result = evaluate_measurements(data)

    assert result["quality"] == "partial"
    assert result["data_completeness_pct"] == 80.0
    assert result["data_validity_pct"] == 80.0
    assert result["confidence"] == 0.8
    assert result["missing_fields"] == "temperature"


def test_invalid_respiratory_rate_uses_configuration_limit():
    result = evaluate_measurements(dict(VALID, respiratory_rate="85"))

    assert result["quality"] == "invalid"
    assert result["data_completeness_pct"] == 100.0
    assert result["data_validity_pct"] == 80.0
    assert result["invalid_fields"] == "respiratory_rate"
    assert result["confidence"] == 0.8


def test_missing_and_invalid_penalties_add_up():
    data = dict(VALID, respiratory_rate="85")
    del data["temperature"]

    result = evaluate_measurements(data)

    assert result["data_completeness_pct"] == 80.0
    assert result["data_validity_pct"] == 60.0
    assert result["confidence"] == 0.6


def test_temperature_25_to_45_is_valid():
    result = evaluate_measurements(dict(VALID, temperature="27"))

    assert result["quality"] == "ok"
    assert result["invalid_fields"] == ""
    assert result["confidence"] == 1.0
