import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import argparse

from Redis.redis_connection import r, check_connection, reset_redis
from Redis.patient_manager import load_patients
from Redis.replay import replay
from Redis.dashboard_queries import (
    show_top_risk,
    show_alerts
)
import pandas as pd


def main():

    parser = argparse.ArgumentParser(
        description="HealthTwin Redis prototype"
    )

    parser.add_argument(
        "--patients",
        default="imports/mongo/patient_clean.csv"
    )

    parser.add_argument(
        "--vitals",
        default="imports/redis/vitals_clean.csv"
    )


    parser.add_argument(
        "--speed",
        type=float,
        default=60
    )

    parser.add_argument(
        "--max-events",
        type=int,
        default=None
    )

    parser.add_argument(
        "--reset",
        action="store_true"
    )

    args = parser.parse_args()

    if not check_connection():
        return

    if args.reset:
        reset_redis()

     # Stays that have vitals (the 177 stays also stored in Cassandra)
    ids = set(
        pd.read_csv(args.vitals, usecols=["patient_id"])["patient_id"].astype(str)
    )

    # Load patient information (only those stays)
    load_patients(args.patients, only_ids=ids)

    # Simulate incoming measurements
    replay(
        args.vitals,
        args.speed,
        args.max_events
    )

    # Display results
    show_top_risk()

    show_alerts()


if __name__ == "__main__":
    main()
