from datetime import datetime, timezone
import statistics

import mongomock
import pytest

from metier.format_evenement import build_event
from stockage.mongo_dossiers_alertes import MongoStore
from stockage.redis_etat_courant import build_alert_doc


def make_store():
    return MongoStore(client=mongomock.MongoClient())


def make_alert(alert_id=1):
    return {
        "alert_id": alert_id,
        "patientunitstayid": 141168,
        "ts": datetime(2026, 1, 1, 1, 35),
        "level": "HIGH",
        "mews": 6,
        "score_type": "FULL",
        "reasons": ["High heart rate"],
        "vitals_snapshot": {
            "hr": 112,
            "rr": 24,
            "spo2": 93,
            "sbp": 98,
            "temp": 38.6,
            "confidence": 1.0,
            "quality": "ok",
        },
        "status": "OPEN",
        "acked_by": None,
        "acked_at": None,
    }


def make_patient(patientunitstayid=141168):
    return {
        "patientunitstayid": patientunitstayid,
        "gender": "Female",
        "age": "87",
        "unittype": "Med-Surg ICU",
    }


def make_analysis(patientunitstayid=141168, window_start=95):
    return {
        "patientunitstayid": patientunitstayid,
        "window_start": window_start,
        "analysis_timestamp": datetime(2026, 1, 1, 1, 35),
        "score_type": "FULL",
        "mews_score": 6,
        "normalized_score": 6.0,
        "mews_complete": True,
        "risk_level": "HIGH",
        "measurements": {"heart_rate": 112.0},
        "quality_indicators": {"available_components": 4},
        "explanatory_factors": [],
        "rule_version": "MEWS_v1",
        "source_dataset": "eICU-CRD",
    }


def make_event(patientunitstayid=141168, offset=95):
    return build_event(
        patientunitstayid,
        offset,
        {
            "heart_rate": "112",
            "respiratory_rate": "24",
            "spo2": "93",
            "systolic_bp": "98",
            "temperature": "38.6",
            "adapted_mews_score": "6",
            "normalized_risk_score": "6.0",
            "risk_level": "HIGH",
            "score_type": "FULL",
            "quality": "ok",
            "confidence": "1.0",
        },
    )


def make_structured_alert(
    alert_id=1,
    patientunitstayid=141168,
    window_start=95,
    analysis_ref=None,
):
    return build_alert_doc(
        str(alert_id),
        make_event(patientunitstayid, window_start),
        ["High heart rate"],
        analysis_ref=analysis_ref,
        window_start=window_start,
        rule_version="MEWS_v1",
        alert_type="MEWS",
    )


def test_insert_alert_is_idempotent():
    store = make_store()

    store.insert_alert(make_alert())
    store.insert_alert(dict(make_alert(), level="CRITICAL"))

    assert store.alerts.count_documents({}) == 1
    saved = store.alerts.find_one({"alert_id": 1})
    assert saved["level"] == "HIGH"
    assert saved["patientunitstayid"] == 141168


def test_acknowledge_alert_updates_document_and_creates_action():
    store = make_store()
    store.insert_alert(make_alert())

    assert store.acknowledge_alert(1, "nurse") is True

    saved = store.alerts.find_one({"alert_id": 1})
    assert saved["status"] == "ACKNOWLEDGED"
    assert saved["acked_by"] == "nurse"
    assert saved["acked_at"] is not None

    action = store.actions.find_one({"alert_id": 1})
    assert action is not None
    assert action["action"] == "ACK"
    assert action["actor"] == "nurse"


def test_acknowledge_unknown_alert_returns_false():
    store = make_store()

    assert store.acknowledge_alert(99, "nurse") is False
    assert store.actions.count_documents({}) == 0


def test_get_open_alerts_excludes_acknowledged():
    store = make_store()
    store.insert_alert(make_alert(1))
    store.insert_alert(make_alert(2))
    store.acknowledge_alert(2, "nurse")

    open_alerts = store.get_open_alerts()

    assert [alert["alert_id"] for alert in open_alerts] == [1]


def test_build_alert_doc_uses_shared_id():
    doc = make_structured_alert(alert_id=7)

    assert doc["alert_id"] == 7
    assert doc["patientunitstayid"] == 141168
    assert doc["type"] == "MEWS"
    assert doc["window_start"] == 95
    assert doc["rule_version"] == "MEWS_v1"
    assert doc["priority"] == "HIGH"
    assert doc["status"] == "OPEN"
    assert doc["reasons"] == ["High heart rate"]
    assert doc["vitals_snapshot"]["hr"] == 112.0


def test_create_alert_is_idempotent_by_rule_identity():
    store = make_store()
    store.create_indexes()
    store.save_patient(make_patient())
    first_ref = store.save_analysis(make_analysis(window_start=95))
    second_ref = store.save_analysis(make_analysis(window_start=100))

    first = store.create_alert(
        make_structured_alert(1, window_start=95, analysis_ref=first_ref)
    )
    second = store.create_alert(
        make_structured_alert(2, window_start=95, analysis_ref=second_ref)
    )

    assert store.alerts.count_documents({}) == 1
    assert first["alert_id"] == 1
    assert second["alert_id"] == 1
    assert second["analysis_ref"] == first_ref


def test_acknowledge_twice_creates_one_nurse_action():
    store = make_store()
    store.insert_alert(make_alert())

    assert store.acknowledge_alert(1, "nurse") is True
    assert store.acknowledge_alert(1, "other") is False

    assert store.nurse_actions.count_documents({"alert_id": 1}) == 1


def test_unknown_patient_has_no_analysis():
    store = make_store()

    assert store.get_patient(999) is None
    assert store.save_analysis(
        {
            "patientunitstayid": 999,
            "window_start": 0,
            "rule_version": "MEWS_v1",
        }
    ) is None
    assert store.get_analyses(999) == []


def test_alert_without_acknowledgement_stays_open():
    store = make_store()
    store.insert_alert(make_alert())

    saved = store.alerts.find_one({"alert_id": 1})

    assert saved["status"] == "OPEN"
    assert store.nurse_actions.count_documents({}) == 0
    assert [alert["alert_id"] for alert in store.list_alerts(status="OPEN")] == [1]


def test_list_alerts_filters_priority_patient_and_period():
    store = make_store()
    store.create_indexes()
    store.save_patient(make_patient())
    analysis_ref = store.save_analysis(make_analysis())
    store.create_alert(
        make_structured_alert(1, analysis_ref=analysis_ref)
    )

    alerts = store.list_alerts(
        status="OPEN",
        priority="HIGH",
        patient=141168,
        period=(datetime(2026, 1, 1), datetime(2026, 1, 2)),
    )

    assert len(alerts) == 1
    assert alerts[0]["alert_id"] == 1


def test_alert_links_analysis_ref():
    store = make_store()
    store.create_indexes()
    store.save_patient(make_patient())
    analysis_ref = store.save_analysis(make_analysis())

    alert = store.create_alert(
        make_structured_alert(1, analysis_ref=analysis_ref)
    )
    analyses = store.get_analyses(141168)

    assert alert["analysis_ref"] == analysis_ref
    assert len(analyses) == 1
    assert analyses[0]["window_start"] == 95


def test_create_indexes_creates_only_agreed_indexes():
    store = make_store()
    store.create_indexes()

    def names(collection):
        return sorted(index["name"] for index in collection.list_indexes())

    assert names(store.patients) == ["_id_", "unique_patientunitstayid"]
    assert names(store.analyses) == ["_id_", "unique_patient_window"]
    assert names(store.alerts) == [
        "_id_",
        "patientunitstayid_created_at",
        "status_created_at",
        "unique_alert_id",
        "unique_patient_type_window_rule",
    ]
    assert names(store.nurse_actions) == ["_id_", "alert_id"]


def test_count_alerts_by_priority_and_status():
    store = make_store()
    store.create_indexes()
    for alert_id, window in ((1, 95), (2, 100), (3, 105)):
        store.create_alert(make_structured_alert(alert_id, window_start=window))
    store.acknowledge_alert(1, "nurse")
    store.acknowledge_alert(2, "nurse")

    assert store.count_alerts_by_priority_and_status() == [
        {"_id": {"priority": "HIGH", "status": "ACKNOWLEDGED"}, "count": 2},
        {"_id": {"priority": "HIGH", "status": "OPEN"}, "count": 1},
    ]


def test_top_stays_by_mews():
    store = make_store()
    store.create_indexes()
    store.save_patient(make_patient(1))
    store.save_patient(make_patient(2))
    store.save_analysis(make_analysis(patientunitstayid=1, window_start=0))
    store.save_analysis(
        dict(
            make_analysis(patientunitstayid=1, window_start=15),
            mews_score=9.0,
            risk_level="CRITICAL",
        )
    )
    store.save_analysis(make_analysis(patientunitstayid=2, window_start=0))

    assert store.top_stays_by_mews() == [
        {"_id": 1, "max_mews": 9.0, "high_risk_analyses": 2},
        {"_id": 2, "max_mews": 6.0, "high_risk_analyses": 1},
    ]


def test_alerts_by_hour():
    store = make_store()
    store.create_indexes()
    store.create_alert(make_structured_alert(1, window_start=95))

    assert store.alerts_by_hour() == [
        {"_id": "2026-01-01 01:00", "count": 1}
    ]


def test_acknowledgement_delay_stats_on_live_mongodb():
    """mongomock has no $sortArray: the delay pipeline runs on live MongoDB."""
    store = None
    try:
        store = MongoStore(server_selection_timeout_ms=5000)
        store.client.admin.command("ping")
    except Exception as exc:
        if store is not None:
            store.close()
        pytest.skip(f"live MongoDB not reachable: {exc}")

    try:
        stats = store.acknowledgement_delay_stats()
        total = store.alerts.count_documents({})
        acked_docs = list(
            store.alerts.find(
                {"status": "ACKNOWLEDGED"},
                {"acked_at": 1, "created_real_at": 1},
            )
        )
        measurable = [
            doc
            for doc in acked_docs
            if doc.get("created_real_at") is not None
            and doc.get("acked_at") is not None
        ]
        delays = sorted(
            (doc["acked_at"] - doc["created_real_at"]).total_seconds() * 1000
            for doc in measurable
        )

        assert set(stats) == {
            "acked",
            "never_acked",
            "missing_created_real_at",
            "mean_ms",
            "median_ms",
        }
        assert stats["acked"] == len(delays)
        assert stats["missing_created_real_at"] == len(acked_docs) - len(delays)
        assert (
            stats["acked"] + stats["never_acked"]
            + stats["missing_created_real_at"]
            == total
        )
        if delays:
            assert abs(stats["mean_ms"] - statistics.fmean(delays)) < 1e-6
            assert abs(stats["median_ms"] - statistics.median(delays)) < 1e-6
        else:
            assert stats["mean_ms"] is None
            assert stats["median_ms"] is None
    finally:
        store.close()


def test_create_alert_stamps_created_real_at_as_utc():
    store = make_store()
    store.create_indexes()

    alert = store.create_alert(make_structured_alert(1, window_start=95))

    # default clients (pymongo and mongomock) read BSON UTC dates back naive
    def as_utc(value):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    created_real = as_utc(alert["created_real_at"])
    assert alert["created_real_at"] is not None
    assert created_real.utcoffset().total_seconds() == 0
    assert as_utc(alert["created_at"]) < created_real
