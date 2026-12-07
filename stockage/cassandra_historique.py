"""
HealthTwin - Cassandra module 

Documented Python interface used by the pipeline / dashboard.
Cassandra = HISTORY of vital signs (one partition per ICU stay, ordered by time).

Format shared with the whole team (columns of vitals_clean.csv):
  patient_id      ICU STAY id (= patientunitstayid, NOT the unique patient id)
  offset_min      minutes since ICU admission
  ts              simulated timestamp = 2026-01-01 00:00 + offset_min (UTC)
  hr, rr, spo2    heart rate (bpm), respiratory rate (/min), SpO2 (%)
  temp            temperature in degrees C
  sbp             systolic blood pressure (invasive if present, else non-invasive)
  temp_converted  True if the temperature was converted from F to C
  invalid_fields  comma-separated names of values dropped as impossible ('' = all ok)
  missing value   not written (UNSET) -> read back as None

Usage:
    from stockage.cassandra_historique import VitalsStore
    with VitalsStore() as store:
        store.insert_measurement(153972, 3000, hr=80, rr=14, spo2=97)
        store.get_latest(153972, 10)
        store.get_range(153972, 0, 120)
"""
import time
from datetime import datetime, timedelta

import pandas as pd

import configuration
from cassandra.cluster import Cluster
from cassandra.concurrent import execute_concurrent_with_args
from cassandra.io.asyncioreactor import AsyncioConnection
from cassandra.query import UNSET_VALUE, dict_factory
from cassandra.policies import AddressTranslator

# Same value as SIM_START in the team's cleaning notebooks.
ANCHOR = datetime(2026, 1, 1)

# Same limits as the team's cleaning notebooks (to be validated with the team).
LIMITS = {
    "hr": (20, 250),
    "rr": (4, 70),
    "spo2": (50, 100),
    "temp": (25, 45),
    "sbp": (40, 300),
}
INT_FIELDS = {"hr", "rr", "spo2", "sbp"}
COLUMNS = ["patient_id", "offset_min", "ts", "hr", "rr", "spo2", "temp", "sbp",
           "temp_converted", "invalid_fields"]


def _is_missing(v):
    if v is None:
        return True
    try:
        return bool(v != v)          # NaN
    except Exception:
        return False


def _num(v, cast):
    # Empty values are left UNSET (not NULL) so Cassandra creates no tombstones.
    return UNSET_VALUE if _is_missing(v) else cast(v)


def event_time_from_offset(offset_min):
    """Simulated timestamp for an offset (minutes since ICU admission)."""
    return ANCHOR + timedelta(minutes=int(offset_min))


def clean_measurement(vitals):
    """Validate one measurement the same way as the team's notebooks.

    vitals: dict with any of hr, rr, spo2, temp, sbp (None / missing = no value).
    Returns (cleaned_dict, invalid_fields, temp_converted).
      - a temperature between 45 and 115 is a Fahrenheit value -> converted to C
      - a value outside its limits is dropped and its name added to invalid_fields
    """
    cleaned, invalid, converted = {}, [], False
    for name, (lo, hi) in LIMITS.items():
        v = vitals.get(name)
        if _is_missing(v):
            cleaned[name] = None
            continue
        if name == "temp" and 45 < v <= 115:
            v = round((v - 32) * 5 / 9, 1)
            converted = True
        if v < lo or v > hi:
            cleaned[name] = None
            invalid.append(name)
        else:
            cleaned[name] = int(v) if name in INT_FIELDS else float(v)
    return cleaned, ",".join(invalid), converted


SIGNALS = ["hr", "rr", "spo2", "temp", "sbp"]


def aggregate_by_window(rows, window_minutes=15):
    """Aggregate measurements per stay and time window.

    Returns mean/min/max for each vital sign, the number of measurements and
    the number of rows with at least one invalid field.
    """

    if not rows:
        return pd.DataFrame()

    data = pd.DataFrame(rows)
    data["window_start"] = (data["offset_min"] // window_minutes) * window_minutes
    data["has_invalid"] = data["invalid_fields"].fillna("").ne("").astype(int)

    aggregated = data.groupby(["patient_id", "window_start"]).agg(
        **{
            f"{signal}_{stat}": (signal, stat)
            for signal in SIGNALS
            for stat in ("mean", "min", "max")
        },
        n_measurements=("offset_min", "count"),
        n_invalid=("has_invalid", "sum"),
    ).reset_index()

    return aggregated


def _params(row):
    """Row dict (keys = COLUMNS) -> parameters of the prepared INSERT."""
    ts = row.get("ts")
    if _is_missing(ts):
        ts = event_time_from_offset(row["offset_min"])
    inv = row.get("invalid_fields")
    conv = row.get("temp_converted")
    return (
        int(row["patient_id"]), int(row["offset_min"]), ts,
        _num(row.get("hr"), int), _num(row.get("rr"), int),
        _num(row.get("spo2"), int), _num(row.get("temp"), float),
        _num(row.get("sbp"), int),
        UNSET_VALUE if _is_missing(conv) else bool(conv),
        "" if _is_missing(inv) else str(inv),
    )

class DockerAddressTranslator(AddressTranslator):
    def translate(self, addr):
        return "127.0.0.1"

class VitalsStore:
    def __init__(
        self,
        hosts=configuration.CASSANDRA_HOSTS,
        port=configuration.CASSANDRA_PORT,
        keyspace=configuration.CASSANDRA_KEYSPACE,
        retries=3,
    ):
        self.retries = retries
        self.cluster = Cluster(
    list(hosts),
    port=port,
    protocol_version=4,
    connect_timeout=30,
    control_connection_timeout=30,
    address_translator=DockerAddressTranslator(),
)
        self.session = self.cluster.connect(keyspace)
        self.session.default_timeout = 60
        self.session.row_factory = dict_factory
        self._insert = self.session.prepare(
            "INSERT INTO vitals_by_stay (patient_id, offset_min, ts, hr, rr, spo2, "
            "temp, sbp, temp_converted, invalid_fields) VALUES (?,?,?,?,?,?,?,?,?,?)"
        )
        self._select_range = self.session.prepare(
            "SELECT * FROM vitals_by_stay WHERE patient_id = ? "
            "AND offset_min >= ? AND offset_min <= ?"
        )
        self._select_latest = self.session.prepare(
            "SELECT * FROM vitals_by_stay WHERE patient_id = ? LIMIT ?"
        )
        self._count = self.session.prepare(
            "SELECT COUNT(*) AS n FROM vitals_by_stay WHERE patient_id = ?"
        )

    # ---------- writes ----------
    def _execute_with_retry(self, stmt, params):
        last = None
        for attempt in range(self.retries):
            try:
                return self.session.execute(stmt, params)
            except Exception as exc:          # timeouts under load
                last = exc
                time.sleep(1 + attempt)
        raise last

    def insert_measurement(self, patient_id, offset_min, **vitals):
        """Validate and store one measurement (hr, rr, spo2, temp, sbp).
        Re-inserting the same (patient_id, offset_min) overwrites it (idempotent).
        Returns the invalid_fields string ('' = everything ok)."""
        cleaned, invalid, converted = clean_measurement(vitals)
        self._execute_with_retry(self._insert, _params(dict(
            cleaned, patient_id=patient_id, offset_min=offset_min,
            temp_converted=converted, invalid_fields=invalid)))
        return invalid

    def insert_row(self, row):
        """Insert an already-clean row (dict with COLUMNS keys), no validation."""
        self._execute_with_retry(self._insert, _params(row))

    def insert_many(self, rows, concurrency=8):
        """Insert already-clean rows (list of dicts) in parallel, retrying timeouts.
        Returns the number of rows that still failed after the retries."""
        pending = [_params(r) for r in rows]
        for _ in range(self.retries):
            results = execute_concurrent_with_args(
                self.session, self._insert, pending,
                concurrency=concurrency, raise_on_first_error=False)
            pending = [p for p, (ok, _) in zip(pending, results) if not ok]
            if not pending:
                return 0
            time.sleep(2)
        return len(pending)

    # ---------- reads ----------
    def get_latest(self, patient_id, limit=20):
        """Last `limit` measurements of a stay, newest first."""
        return list(self.session.execute(
            self._select_latest, (int(patient_id), int(limit))))

    def get_range(self, patient_id, start_offset, end_offset):
        """Measurements with start_offset <= offset_min <= end_offset, newest first."""
        return list(self.session.execute(
            self._select_range, (int(patient_id), int(start_offset), int(end_offset))))

    def get_all(self, patient_id):
        return self.get_range(patient_id, -2**31 + 1, 2**31 - 1)

    def count(self, patient_id):
        """Number of rows of one stay (single partition: fast)."""
        return self.session.execute(self._count, (int(patient_id),)).one()["n"]

    def list_stays(self, limit=None):
        """Distinct stay ids present in the table (full scan: use sparingly)."""
        q = "SELECT DISTINCT patient_id FROM vitals_by_stay"
        if limit:
            q += f" LIMIT {int(limit)}"
        return [r["patient_id"] for r in self.session.execute(q)]

    # ---------- housekeeping ----------
    def close(self):
        self.cluster.shutdown()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


if __name__ == "__main__":
    with VitalsStore() as store:
        pid = sorted(store.list_stays())[0]
        print(f"Stay {pid}: {store.count(pid)} rows. Latest 3:")
        for r in store.get_latest(pid, 3):
            print(r)
