"""
Plan step 6 - reproducible export from Cassandra for graphs / ML.

Two modes:
  RAW         one row per measurement (default)
  AGGREGATED  one row per stay and time window (--window-minutes N):
              mean/min/max of hr, rr, spo2, temp, sbp, number of measurements
              and number of rows with an invalid field.

Output is deterministic: stays sorted by id, rows sorted by offset.
If --patients patient_clean.csv is given and has a 'uniquepid' column, it is added
so that the model team can split train/test BY PATIENT (no leakage).

Examples:
  python export_data.py --out vitals_raw.csv
  python export_data.py --window-minutes 60 --out vitals_hourly.csv --patients patient_clean.csv
  python export_data.py --stays 153972 --start 0 --end 720 --out sample.csv
  python export_data.py --limit-stays 20 --out small.csv
"""
import argparse
import csv

import pandas as pd

from cassandra_module import COLUMNS, VitalsStore

SIGNALS = ["hr", "rr", "spo2", "temp", "sbp"]

ap = argparse.ArgumentParser()
ap.add_argument("--out", default="vitals_export.csv")
ap.add_argument("--stays", help="comma-separated patient_id values (default: all stays)")
ap.add_argument("--limit-stays", type=int, help="only the first N stays (sorted by id)")
ap.add_argument("--start", type=int, help="first offset (minutes) to export")
ap.add_argument("--end", type=int, help="last offset (minutes) to export")
ap.add_argument("--window-minutes", type=int, help="aggregate per window of N minutes")
ap.add_argument("--patients", help="patient_clean.csv, to add uniquepid")
args = ap.parse_args()

lo = args.start if args.start is not None else -2**31 + 1
hi = args.end if args.end is not None else 2**31 - 1

with VitalsStore() as store:
    if args.stays:
        stays = sorted(int(s) for s in args.stays.split(","))
    else:
        stays = sorted(store.list_stays())
    if args.limit_stays:
        stays = stays[: args.limit_stays]
    print(f"Exporting {len(stays)} stays...")

    n_rows = 0
    if args.window_minutes is None:
        # ---- RAW: streamed to disk stay by stay (low memory) ----
        with open(args.out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS)
            w.writeheader()
            for i, s in enumerate(stays, 1):
                rows = sorted(store.get_range(s, lo, hi), key=lambda r: r["offset_min"])
                w.writerows(rows)
                n_rows += len(rows)
                if i % 50 == 0:
                    print(f"  {i}/{len(stays)} stays, {n_rows} rows")
        df = None
    else:
        # ---- AGGREGATED ----
        W = args.window_minutes
        parts = []
        for i, s in enumerate(stays, 1):
            rows = store.get_range(s, lo, hi)
            if not rows:
                continue
            d = pd.DataFrame(rows)
            d["window_start"] = (d["offset_min"] // W) * W
            d["has_invalid"] = d["invalid_fields"].fillna("").ne("").astype(int)
            agg = d.groupby("window_start").agg(
                **{f"{c}_{fn}": (c, fn) for c in SIGNALS for fn in ("mean", "min", "max")},
                n_measurements=("offset_min", "count"),
                n_invalid=("has_invalid", "sum"),
            ).reset_index()
            agg.insert(0, "patient_id", s)
            parts.append(agg)
            n_rows += len(d)
            if i % 50 == 0:
                print(f"  {i}/{len(stays)} stays")
        df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()

# ---- optional: add uniquepid ----
if args.patients:
    p = pd.read_csv(args.patients)
    if "uniquepid" in p.columns:
        p = (p[["patientunitstayid", "uniquepid"]]
             .rename(columns={"patientunitstayid": "patient_id"})
             .drop_duplicates("patient_id"))
        if df is None:                                    # raw: re-read the file we wrote
            df = pd.read_csv(args.out)
        df = df.merge(p, on="patient_id", how="left")
    else:
        print("Warning: no 'uniquepid' column in", args.patients)

if df is not None:
    df.to_csv(args.out, index=False, float_format="%.2f")
    print(f"Wrote {len(df)} rows to {args.out} (from {n_rows} Cassandra rows)")
else:
    print(f"Wrote {n_rows} rows to {args.out}")
