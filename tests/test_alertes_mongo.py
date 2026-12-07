from datetime import datetime

import mongomock

from stockage.mongo_dossiers_alertes import MongoStore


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
    assert saved["status"] == "ACKED"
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
