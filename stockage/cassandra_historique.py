"""
HealthTwin - Cassandra history of vital signs.

One partition per ICU stay (patientunitstayid), ordered by time.

Columns:
  patientunitstayid  ICU stay id, same name as Redis and MongoDB
  offset_min         minutes since ICU admission
  ts                 simulated timestamp = 2026-01-01 00:00 + offset_min
  hr, rr, spo2       heart rate (bpm), respiratory rate (/min), SpO2 (%)
  temp               temperature in degrees C
  sbp                systolic blood pressure (mmHg)
  temp_converted     True if the temperature was converted from F to C
  invalid_fields     comma-separated values dropped as impossible ('' = all ok)
  missing value      not written (UNSET) -> read back as None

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
from cassandra.query import UNSET_VALUE, dict_factory
from cassandra.policies import AddressTranslator

ANCHOR = datetime(2026, 1, 1)

LIMITS = {
    "hr": configuration.LIMITS["heart_rate"],
    "rr": configuration.LIMITS["respiratory_rate"],
    "spo2": configuration.LIMITS["spo2"],
    "temp": configuration.LIMITS["temperature"],
    "sbp": configuration.LIMITS["systolic_bp"],
}
COLUMNS = [
    "patientunitstayid",
    "offset_min",
    "ts",
    "hr",
    "rr",
    "spo2",
    "temp",
    "sbp",
    "temp_converted",
    "invalid_fields",
]


def _is_missing(v):
    if v is None:
        return True
    try:
        return bool(v != v)
    except Exception:
        return False


def _num(v, cast):
    return UNSET_VALUE if _is_missing(v) else cast(v)


def event_time_from_offset(offset_min):
    """Simulated timestamp for an offset (minutes since ICU admission)."""
    return ANCHOR + timedelta(minutes=int(offset_min))


def clean_measurement(vitals):
    """Validate one measurement (hr, rr, spo2, temp, sbp).

    Returns (cleaned_dict, invalid_fields, temp_converted).
    A temperature between 45 and 115 is a Fahrenheit value converted to C.
    """
    cleaned, invalid, converted = {}, [], False
    for name, (lo, hi) in LIMITS.items():
        v = vitals.get(name)
        if _is_missing(v):
            cleaned[name] = None
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            cleaned[name] = None
            invalid.append(name)
            continue
        if name == "temp" and 45 < v <= 115:
            v = round((v - 32) * 5 / 9, 1)
            converted = True
        if v < lo or v > hi:
            cleaned[name] = None
            invalid.append(name)
        else:
            cleaned[name] = v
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

    aggregated = data.groupby(["patientunitstayid", "window_start"]).agg(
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
        int(row["patientunitstayid"]),
        int(row["offset_min"]),
        ts,
        _num(row.get("hr"), float),
        _num(row.get("rr"), float),
        _num(row.get("spo2"), float),
        _num(row.get("temp"), float),
        _num(row.get("sbp"), float),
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
        connect_timeout=30,
        control_connection_timeout=30,
    ):
        self.retries = retries
        self.cluster = Cluster(
            list(hosts),
            port=port,
            protocol_version=4,
            connect_timeout=connect_timeout,
            control_connection_timeout=control_connection_timeout,
            address_translator=DockerAddressTranslator(),
        )
        self.session = self.cluster.connect(keyspace)
        self.session.default_timeout = 60
        self.session.row_factory = dict_factory
        self._insert = self.session.prepare(
            "INSERT INTO vitals_by_stay (patientunitstayid, offset_min, ts, hr, "
            "rr, spo2, temp, sbp, temp_converted, invalid_fields) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)"
        )
        self._select_range = self.session.prepare(
            "SELECT * FROM vitals_by_stay WHERE patientunitstayid = ? "
            "AND offset_min >= ? AND offset_min <= ?"
        )
        self._select_latest = self.session.prepare(
            "SELECT * FROM vitals_by_stay WHERE patientunitstayid = ? LIMIT ?"
        )
        self._count = self.session.prepare(
            "SELECT COUNT(*) AS n FROM vitals_by_stay WHERE patientunitstayid = ?"
        )

    def _execute_with_retry(self, stmt, params):
        last = None
        for attempt in range(self.retries):
            try:
                return self.session.execute(stmt, params)
            except Exception as exc:
                last = exc
                time.sleep(1 + attempt)
        raise last

    def insert_measurement(self, patientunitstayid, offset_min, **vitals):
        """Validate and store one measurement (hr, rr, spo2, temp, sbp).

        Re-inserting the same (patientunitstayid, offset_min) overwrites it.
        Returns the invalid_fields string ('' = everything ok).
        """
        cleaned, invalid, converted = clean_measurement(vitals)
        self._execute_with_retry(
            self._insert,
            _params(
                dict(
                    cleaned,
                    patientunitstayid=patientunitstayid,
                    offset_min=offset_min,
                    temp_converted=converted,
                    invalid_fields=invalid,
                )
            ),
        )
        return invalid

    def insert_row(self, row):
        """Insert an already-clean row (dict with COLUMNS keys), no validation."""
        self._execute_with_retry(self._insert, _params(row))

    def insert_many(self, rows, concurrency=8):
        """Insert already-clean rows in parallel, retrying timeouts.

        Returns the number of rows that still failed after the retries.
        """
        pending = [_params(r) for r in rows]
        for _ in range(self.retries):
            results = execute_concurrent_with_args(
                self.session,
                self._insert,
                pending,
                concurrency=concurrency,
                raise_on_first_error=False,
            )
            pending = [p for p, (ok, _) in zip(pending, results) if not ok]
            if not pending:
                return 0
            time.sleep(2)
        return len(pending)

    def get_latest(self, patientunitstayid, limit=20):
        """Last `limit` measurements of a stay, newest first."""
        return list(
            self.session.execute(
                self._select_latest,
                (int(patientunitstayid), int(limit)),
            )
        )

    def get_range(self, patientunitstayid, start_offset, end_offset):
        """Measurements with start_offset <= offset_min <= end_offset."""
        return list(
            self.session.execute(
                self._select_range,
                (
                    int(patientunitstayid),
                    int(start_offset),
                    int(end_offset),
                ),
            )
        )

    def get_all(self, patientunitstayid):
        return self.get_range(patientunitstayid, -2**31 + 1, 2**31 - 1)

    def count(self, patientunitstayid):
        """Number of rows of one stay (single partition: fast)."""
        return self.session.execute(
            self._count, (int(patientunitstayid),)
        ).one()["n"]

    def list_stays(self, limit=None):
        """Distinct stay ids present in the table (full scan: use sparingly)."""
        q = "SELECT DISTINCT patientunitstayid FROM vitals_by_stay"
        if limit:
            q += f" LIMIT {int(limit)}"
        return [r["patientunitstayid"] for r in self.session.execute(q)]

    def aggregate_stay_windows(self, patientunitstayid, window_minutes=15):
        """How do the vital signs of one stay evolve per time window?

        Reads every row of the stay and returns one aggregate row per window
        (mean/min/max per signal, number of measurements, invalid rows).
        """
        rows = self.get_all(patientunitstayid)
        return aggregate_by_window(rows, window_minutes)

    def close(self):
        self.cluster.shutdown()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


if __name__ == "__main__":
    with VitalsStore() as store:
        patientunitstayid = sorted(store.list_stays())[0]
        print(
            f"Stay {patientunitstayid}: {store.count(patientunitstayid)} rows. "
            "Latest 3:"
        )
        for r in store.get_latest(patientunitstayid, 3):
            print(r)
