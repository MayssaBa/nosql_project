from datetime import datetime, timezone

from pymongo import ASCENDING, MongoClient

import configuration


def _as_utc(value):
    """Return the instant as a timezone-aware UTC datetime (BSON UTC date)."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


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
        if doc.get("ts") is not None:
            doc["ts"] = _as_utc(doc["ts"])
        doc["created_at"] = _as_utc(
            doc.get("created_at") or doc.get("ts") or datetime.now(timezone.utc)
        )
        doc["created_real_at"] = _as_utc(
            doc.get("created_real_at") or datetime.now(timezone.utc)
        )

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
        if doc.get("ts") is not None:
            doc["ts"] = _as_utc(doc["ts"])
        doc["created_at"] = _as_utc(
            doc.get("created_at") or doc.get("ts") or datetime.now(timezone.utc)
        )
        doc["created_real_at"] = _as_utc(
            doc.get("created_real_at") or datetime.now(timezone.utc)
        )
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
                    "status": "ACKNOWLEDGED",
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

    def count_alerts_by_priority_and_status(self):
        """How many alerts are there for each priority/status combination?"""
        pipeline = [
            {
                "$group": {
                    "_id": {"priority": "$priority", "status": "$status"},
                    "count": {"$sum": 1},
                }
            },
            {"$sort": {"count": -1}},
        ]
        return list(self.alerts.aggregate(pipeline))

    def acknowledgement_delay_stats(self):
        """How long does a nurse take to acknowledge an alert?

        Measures acked_at - created_real_at (real wall-clock, in ms).
        Never-acknowledged alerts, and alerts acknowledged before
        created_real_at existed, are excluded from the mean and the median
        and counted separately.
        """
        measurable = {
            "$and": [
                {"$eq": ["$status", "ACKNOWLEDGED"]},
                {"$gt": ["$created_real_at", None]},
                {"$gt": ["$acked_at", None]},
            ]
        }
        delay = {"$subtract": ["$acked_at", "$created_real_at"]}
        middle_two = {
            "$avg": [
                {
                    "$arrayElemAt": [
                        "$sorted_delays",
                        {
                            "$floor": {
                                "$divide": [
                                    {"$subtract": [{"$size": "$sorted_delays"}, 1]},
                                    2,
                                ]
                            }
                        },
                    ]
                },
                {
                    "$arrayElemAt": [
                        "$sorted_delays",
                        {
                            "$ceil": {
                                "$divide": [
                                    {"$subtract": [{"$size": "$sorted_delays"}, 1]},
                                    2,
                                ]
                            }
                        },
                    ]
                },
            ]
        }
        pipeline = [
            {
                "$group": {
                    "_id": None,
                    "acked": {"$sum": {"$cond": [measurable, 1, 0]}},
                    "never_acked": {
                        "$sum": {
                            "$cond": [
                                {"$eq": ["$status", "ACKNOWLEDGED"]},
                                0,
                                1,
                            ]
                        }
                    },
                    "missing_created_real_at": {
                        "$sum": {
                            "$cond": [
                                {
                                    "$and": [
                                        {"$eq": ["$status", "ACKNOWLEDGED"]},
                                        {"$not": [measurable]},
                                    ]
                                },
                                1,
                                0,
                            ]
                        }
                    },
                    "mean_ms": {"$avg": {"$cond": [measurable, delay, "$$REMOVE"]}},
                    "delays": {
                        "$push": {"$cond": [measurable, delay, "$$REMOVE"]}
                    },
                }
            },
            {
                "$project": {
                    "_id": 0,
                    "acked": 1,
                    "never_acked": 1,
                    "missing_created_real_at": 1,
                    "mean_ms": 1,
                    "sorted_delays": {
                        "$sortArray": {"input": "$delays", "sortBy": 1}
                    },
                }
            },
            {
                "$project": {
                    "acked": 1,
                    "never_acked": 1,
                    "missing_created_real_at": 1,
                    "mean_ms": 1,
                    "median_ms": {
                        "$cond": [
                            {"$gt": [{"$size": "$sorted_delays"}, 0]},
                            middle_two,
                            None,
                        ]
                    },
                }
            },
        ]
        result = list(self.alerts.aggregate(pipeline))
        if not result:
            return {
                "acked": 0,
                "never_acked": 0,
                "missing_created_real_at": 0,
                "mean_ms": None,
                "median_ms": None,
            }
        return result[0]

    def top_stays_by_mews(self, limit=10):
        """Which stays reach the highest MEWS and how many high-risk analyses?"""
        pipeline = [
            {
                "$group": {
                    "_id": "$patientunitstayid",
                    "max_mews": {"$max": "$mews_score"},
                    "high_risk_analyses": {
                        "$sum": {
                            "$cond": [
                                {
                                    "$in": [
                                        "$risk_level",
                                        ["HIGH", "CRITICAL"],
                                    ]
                                },
                                1,
                                0,
                            ]
                        }
                    },
                }
            },
            {"$sort": {"max_mews": -1, "high_risk_analyses": -1}},
            {"$limit": int(limit)},
        ]
        return list(self.analyses.aggregate(pipeline))

    def alerts_by_hour(self):
        """In which hour of the simulated timeline were the alerts raised?"""
        pipeline = [
            {
                "$group": {
                    "_id": {
                        "$dateToString": {
                            "format": "%Y-%m-%d %H:00",
                            "date": "$created_at",
                        }
                    },
                    "count": {"$sum": 1},
                }
            },
            {"$sort": {"_id": 1}},
        ]
        return list(self.alerts.aggregate(pipeline))

    def close(self):
        self.client.close()

    def list_patient_ids(self):
        """Return sorted list of distinct patientunitstayid from patients collection."""
        return sorted(self.patients.distinct("patientunitstayid"))

    def get_alert_actions(self, alert_id):
        """Return nurse actions history for a given alert_id, sorted by timestamp."""
        try:
            actions = list(
                self.nurse_actions.find({"alert_id": int(alert_id)}).sort("ts", 1)
            )
            return actions
        except Exception:
            return []
