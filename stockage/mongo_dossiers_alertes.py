from datetime import datetime, timezone

from pymongo import ASCENDING, MongoClient

import configuration


class MongoStore:
    """Patients, analyses, alerts and nurse actions stored in MongoDB."""

    def __init__(
        self,
        client=None,
        uri=configuration.MONGO_URI,
        db_name=configuration.MONGO_DB,
        server_selection_timeout_ms=30000,
    ):
        self.client = client or MongoClient(
            uri,
            serverSelectionTimeoutMS=server_selection_timeout_ms,
        )
        self.db = self.client[db_name]
        self.patients = self.db[configuration.MONGO_PATIENTS_COLLECTION]
        self.analyses = self.db[configuration.MONGO_ANALYSES_COLLECTION]
        self.alerts = self.db[configuration.MONGO_ALERTS_COLLECTION]
        self.nurse_actions = self.db[configuration.MONGO_ACTIONS_COLLECTION]
        self.actions = self.nurse_actions

    def create_indexes(self):
        """Create the agreed indexes and drop any other index."""
        self.patients.create_index(
            "patientunitstayid",
            unique=True,
            name="unique_patientunitstayid",
        )
        self.analyses.create_index(
            [
                ("patientunitstayid", ASCENDING),
                ("window_start", ASCENDING),
            ],
            unique=True,
            name="unique_patient_window",
        )
        self.alerts.create_index(
            [
                ("patientunitstayid", ASCENDING),
                ("type", ASCENDING),
                ("window_start", ASCENDING),
                ("rule_version", ASCENDING),
            ],
            unique=True,
            name="unique_patient_type_window_rule",
        )
        self.alerts.create_index(
            "alert_id",
            unique=True,
            name="unique_alert_id",
        )
        self.alerts.create_index(
            [("status", ASCENDING), ("created_at", ASCENDING)],
            name="status_created_at",
        )
        self.alerts.create_index(
            [
                ("patientunitstayid", ASCENDING),
                ("created_at", ASCENDING),
            ],
            name="patientunitstayid_created_at",
        )
        self.nurse_actions.create_index("alert_id", name="alert_id")

        agreed = {
            self.patients: {"_id_", "unique_patientunitstayid"},
            self.analyses: {"_id_", "unique_patient_window"},
            self.alerts: {
                "_id_",
                "unique_patient_type_window_rule",
                "unique_alert_id",
                "status_created_at",
                "patientunitstayid_created_at",
            },
            self.nurse_actions: {"_id_", "alert_id"},
        }
        for collection, names in agreed.items():
            for index in collection.list_indexes():
                if index["name"] not in names:
                    try:
                        collection.drop_index(index["name"])
                    except Exception:
                        pass

    def save_patient(self, patient_doc):
        doc = dict(patient_doc)
        doc["patientunitstayid"] = int(doc["patientunitstayid"])
        self.patients.update_one(
            {"patientunitstayid": doc["patientunitstayid"]},
            {"$set": doc},
            upsert=True,
        )
        return doc["patientunitstayid"]

    def get_patient(self, patientunitstayid):
        return self.patients.find_one(
            {"patientunitstayid": int(patientunitstayid)}
        )

    def save_analysis(
        self,
        analysis_doc=None,
        patientunitstayid=None,
        mews_score=None,
        risk_level=None,
        quality_indicators=None,
        explanatory_factors=None,
        rule_version="MEWS_v1",
        **extra,
    ):
        if isinstance(analysis_doc, dict):
            doc = dict(analysis_doc)
            doc.update(extra)
            if patientunitstayid is not None:
                doc["patientunitstayid"] = patientunitstayid
            if mews_score is not None:
                doc["mews_score"] = mews_score
            if risk_level is not None:
                doc["risk_level"] = risk_level
            if quality_indicators is not None:
                doc["quality_indicators"] = quality_indicators
            if explanatory_factors is not None:
                doc["explanatory_factors"] = explanatory_factors
            doc.setdefault("rule_version", rule_version)
        else:
            doc = dict(extra)
            doc["patientunitstayid"] = (
                analysis_doc
                if analysis_doc is not None
                else patientunitstayid
            )
            doc["mews_score"] = mews_score
            doc["risk_level"] = risk_level
            doc["quality_indicators"] = quality_indicators
            doc["explanatory_factors"] = explanatory_factors
            doc["rule_version"] = rule_version

        if doc.get("patientunitstayid") is None:
            raise ValueError("patientunitstayid is required")

        doc["patientunitstayid"] = int(doc["patientunitstayid"])
        doc.setdefault("window_start", 0)
        doc["window_start"] = int(doc["window_start"])
        doc.setdefault("rule_version", rule_version)
        doc.setdefault("source_dataset", "eICU-CRD")
        timestamp = doc.get("analysis_timestamp") or datetime.now(timezone.utc)
        doc.setdefault("analysis_timestamp", timestamp)

        if self.get_patient(doc["patientunitstayid"]) is None:
            return None

        query = {
            "patientunitstayid": doc["patientunitstayid"],
            "window_start": doc["window_start"],
            "rule_version": doc["rule_version"],
        }
        fields = {
            key: value
            for key, value in doc.items()
            if key not in ("_id", "analysis_timestamp")
        }
        self.analyses.update_one(
            query,
            {
                "$set": fields,
                "$setOnInsert": {"analysis_timestamp": timestamp},
            },
            upsert=True,
        )
        saved = self.analyses.find_one(query, {"_id": 1})
        return saved["_id"] if saved else None

    def get_analyses(self, patientunitstayid):
        return list(
            self.analyses.find(
                {"patientunitstayid": int(patientunitstayid)}
            ).sort("window_start", 1)
        )

    def create_alert(self, alert_doc):
        doc = dict(alert_doc)
        for field in (
            "patientunitstayid",
            "type",
            "window_start",
            "rule_version",
        ):
            if doc.get(field) is None:
                raise ValueError(f"{field} is required")

        doc["patientunitstayid"] = int(doc["patientunitstayid"])
        doc["window_start"] = int(doc["window_start"])
        if "alert_id" in doc:
            doc["alert_id"] = int(doc["alert_id"])
        doc.setdefault("created_at", doc.get("ts") or datetime.now(timezone.utc))

        query = {
            "patientunitstayid": doc["patientunitstayid"],
            "type": doc["type"],
            "window_start": doc["window_start"],
            "rule_version": doc["rule_version"],
        }
        insert_doc = {
            key: value for key, value in doc.items() if key != "_id"
        }
        self.alerts.update_one(
            query,
            {"$setOnInsert": insert_doc},
            upsert=True,
        )
        return self.alerts.find_one(query)

    def insert_alert(self, alert_doc):
        """Insert an alert once; re-inserting the same alert_id is ignored."""
        if {"type", "window_start", "rule_version"}.issubset(alert_doc):
            saved = self.create_alert(alert_doc)
            return saved["alert_id"] if saved else None

        doc = dict(alert_doc)
        doc.setdefault("created_at", doc.get("ts") or datetime.now(timezone.utc))
        self.alerts.update_one(
            {"alert_id": doc["alert_id"]},
            {"$setOnInsert": doc},
            upsert=True,
        )
        return doc["alert_id"]

    def list_alerts(self, status=None, priority=None, patient=None, period=None):
        query = {}

        if status is not None:
            query["status"] = status
        if priority is not None:
            query["priority"] = priority
        if patient is not None:
            query["patientunitstayid"] = int(patient)
        if period is not None:
            start, end = period
            query["created_at"] = {"$gte": start, "$lt": end}

        return list(self.alerts.find(query).sort("created_at", -1))

    def acknowledge_alert(self, alert_id, acked_by=None):
        now = datetime.now(timezone.utc)
        result = self.alerts.update_one(
            {"alert_id": int(alert_id), "status": "OPEN"},
            {
                "$set": {
                    "status": "ACKED",
                    "acked_by": acked_by,
                    "acked_at": now,
                }
            },
        )
        if result.modified_count == 0:
            return False

        alert = self.alerts.find_one(
            {"alert_id": int(alert_id)},
            {"patientunitstayid": 1},
        )
        action = {
            "alert_id": int(alert_id),
            "action": "ACK",
            "actor": acked_by,
            "ts": now,
        }
        if alert and "patientunitstayid" in alert:
            action["patientunitstayid"] = alert["patientunitstayid"]

        self.nurse_actions.insert_one(action)
        return True

    def get_open_alerts(self, limit=100):
        """Return the most recent open alerts."""
        cursor = (
            self.alerts.find({"status": "OPEN"})
            .sort("created_at", -1)
            .limit(limit)
        )
        return list(cursor)

    def close(self):
        self.client.close()
