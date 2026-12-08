"""
Live Cassandra tests.

Script (step 4) - re-running writes must not create duplicate rows:
Test 1: re-insert every row of one stay with identical values -> row count unchanged.
Test 2: insert the same primary key with a different heart rate -> still one row
        (value replaced, not duplicated), then restore the original value.

Usage:  python -m tests.test_idempotence_cassandra [patientunitstayid]

pytest - test_aggregate_stay_windows_on_live_cassandra checks the window
aggregation against the live cluster (skipped when Cassandra is down).

The script checks run only when this file is executed as a script, so
importing it (pytest collection) never touches the live cluster.
"""
import sys

import pytest

from stockage.cassandra_historique import VitalsStore


def main():
    with VitalsStore() as store:
        pid = int(sys.argv[1]) if len(sys.argv) > 1 else sorted(store.list_stays())[0]
        rows = store.get_all(pid)
        before = store.count(pid)
        print(f"Stay {pid}: {before} rows in Cassandra ({len(rows)} read back)")

        # ---- Test 1: identical re-insertion ----
        for r in rows:
            store.insert_row(r)
        after = store.count(pid)
        ok1 = after == before
        print(f"Test 1 - re-inserted {len(rows)} identical rows: "
              f"count {before} -> {after}   {'PASS' if ok1 else 'FAIL'}")

        # ---- Test 2: same key, different value ----
        sample = next((r for r in rows if r["hr"] is not None), None)
        if sample is None:
            print("Test 2 - skipped (no heart rate value in this stay)")
            ok2 = True
        else:
            off, original = sample["offset_min"], sample["hr"]
            store.insert_row(dict(sample, hr=original + 1))
            n_changed = store.count(pid)
            value_now = store.get_range(pid, off, off)[0]["hr"]
            store.insert_row(sample)                      # restore
            value_back = store.get_range(pid, off, off)[0]["hr"]
            ok2 = (n_changed == before and value_now == original + 1
                   and value_back == original and store.count(pid) == before)
            print(f"Test 2 - offset {off}: hr {original} -> {value_now} -> {value_back}, "
                  f"count stays {n_changed}   {'PASS' if ok2 else 'FAIL'}")

        print("\nRESULT:", "PASS - no duplicate rows" if (ok1 and ok2) else "FAIL")


if __name__ == "__main__":
    main()


def test_aggregate_stay_windows_on_live_cassandra():
    """One aggregate row per 15-minute window of one stay, all rows counted."""
    try:
        store = VitalsStore(connect_timeout=5, control_connection_timeout=5)
    except Exception as exc:
        pytest.skip(f"live Cassandra not reachable: {exc}")

    try:
        stays = sorted(store.list_stays())
        if not stays:
            pytest.skip("vitals_by_stay is empty")

        pid = stays[0]
        windows = store.aggregate_stay_windows(pid, window_minutes=15)

        assert not windows.empty
        assert (windows["window_start"] % 15 == 0).all()
        assert int(windows["n_measurements"].sum()) == store.count(pid)
    finally:
        store.close()
