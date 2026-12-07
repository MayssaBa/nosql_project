from datetime import datetime, timezone

from pymongo import MongoClient

import configuration


class MongoStore:
    """Alert and nurse action documents stored in MongoDB."""

    def __init__(
        self,
        client=None,
        uri=configuration.MONGO_URI,
        db_name=configuration.MONGO_DB,
    ):
        self.client = client or MongoClient(uri)
        self.db = self.client[db_name]
        self.alerts = self.db[configuration.MONGO_ALERTS_COLLECTION]
        self.actions = self.db[configuration.MONGO_ACTIONS_COLLECTION]

    def insert_alert(self, alert_doc):
        """Insert an alert once; re-inserting the same alert_id is ignored."""
        self.alerts.update_one(
            {"alert_id": alert_doc["alert_id"]},
            {"$setOnInsert": alert_doc},
            upsert=True,
        )
        return alert_doc["alert_id"]

    def acknowledge_alert(self, alert_id, acked_by=None):
        """Mark an alert as acknowledged and record the nurse action."""
        now = datetime.now(timezone.utc)
        result = self.alerts.update_one(
            {"alert_id": int(alert_id)},
            {
                "$set": {
                    "status": "ACKED",
                    "acked_by": acked_by,
                    "acked_at": now,
                }
            },
        )
        if result.matched_count:
            self.actions.insert_one(
                {
                    "alert_id": int(alert_id),
                    "action": "ACK",
                    "actor": acked_by,
                    "ts": now,
                }
            )
        return result.matched_count > 0

    def get_open_alerts(self, limit=100):
        """Return the most recent open alerts."""
        cursor = self.alerts.find({"status": "OPEN"}).sort("ts", -1).limit(limit)
        return list(cursor)

    def close(self):
        self.client.close()
