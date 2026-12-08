"""
Plan step 5 - history queries: latest measurements and a time window.

Usage:  python demo_queries.py [patient_id]
"""
import sys

from cassandra_module import VitalsStore


def fmt(v):
    return "-" if v is None else v


def show(rows, n=8):
    print(f"{'offset':>7}  {'ts':<19}  {'HR':>4}  {'RR':>4}  {'SpO2':>5}  {'SBP':>4}  invalid")
    for r in rows[:n]:
        print(f"{r['offset_min']:>7}  {str(r['ts']):<19}  {fmt(r['hr']):>4}  "
              f"{fmt(r['rr']):>4}  {fmt(r['spo2']):>5}  {fmt(r['sbp']):>4}  "
              f"{r['invalid_fields'] or '-'}")


with VitalsStore() as store:
    pid = int(sys.argv[1]) if len(sys.argv) > 1 else sorted(store.list_stays())[0]
    print(f"ICU stay {pid}: {store.count(pid)} measurements stored in Cassandra\n")

    print("Query 1 - last 8 measurements (newest first):")
    latest = store.get_latest(pid, 8)
    show(latest)

    last = latest[0]["offset_min"]
    rows = store.get_range(pid, last - 120, last)
    print(f"\nQuery 2 - last 2 hours (offsets {last - 120} to {last}): "
          f"{len(rows)} measurements")
    show(rows)
