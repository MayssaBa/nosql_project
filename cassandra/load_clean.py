"""
Load the team's cleaned dataset (vitals_clean.csv) into Cassandra.

The cleaning (limits, F->C conversion, duplicates, merge of vitalPeriodic and
vitalAperiodic) is done upstream by the team's notebooks. This script only stores
the result. Re-running it is safe: the primary key (patient_id, offset_min) makes
every insert an overwrite, never a duplicate.

Usage:  python load_clean.py [path/to/vitals_clean.csv]
"""
import sys

import pandas as pd

from cassandra_module import COLUMNS, VitalsStore

CLEAN_FILE = sys.argv[1] if len(sys.argv) > 1 else "vitals_clean.csv"
CHUNK = 5000

df = pd.read_csv(CLEAN_FILE, dtype={"invalid_fields": "string"})
missing = [c for c in COLUMNS if c not in df.columns]
if missing:
    sys.exit(f"Columns missing in {CLEAN_FILE}: {missing}\nFound: {list(df.columns)}")

df["ts"] = pd.to_datetime(df["ts"])
df["invalid_fields"] = df["invalid_fields"].fillna("").astype(str)
df["temp_converted"] = df["temp_converted"].fillna(False).astype(bool)
df = df.sort_values(["patient_id", "offset_min"]).reset_index(drop=True)

stays = sorted(int(s) for s in df["patient_id"].unique())
print(f"{CLEAN_FILE}: {len(df)} rows, {len(stays)} stays")

records = df[COLUMNS].to_dict("records")
for r in records:
    r["ts"] = r["ts"].to_pydatetime()

total_failed = 0
with VitalsStore() as store:
    print("Connected to Cassandra.")
    for i in range(0, len(records), CHUNK):
        total_failed += store.insert_many(records[i:i + CHUNK])
        print(f"  {min(i + CHUNK, len(records))}/{len(records)} rows sent "
              f"| failed so far: {total_failed}")

    stored = sum(store.count(s) for s in stays)

print("\nDONE.")
print(f"Rows in file: {len(df)} | rows stored in Cassandra: {stored} "
      f"| stays: {len(stays)} | failed: {total_failed}")
print("OK: counts match." if stored == len(df) and total_failed == 0
      else "WARNING: counts differ - run again and check the errors above.")
