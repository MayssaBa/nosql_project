
import argparse

from redis_connection import r, check_connection
from patient_manager import load_patients
from replay import replay
from dashboard_queries import (
    show_top_risk,
    show_alerts
)


def main():

    parser = argparse.ArgumentParser(
        description="HealthTwin Redis prototype"
    )

    parser.add_argument(
        "--patients",
        default="data/patient_clean.csv"
    )

    parser.add_argument(
        "--periodic",
        default="data/vitalPeriodic.csv"
    )

    parser.add_argument(
        "--aperiodic",
        default="data/vitalAperiodic.csv"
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

        for key in r.scan_iter("patient:*"):
            r.delete(key)

        for key in r.scan_iter("alert:*"):
            r.delete(key)

        r.delete(
            "patient_risk",
            "active_alerts",
            "alert_counter"
        )

        print("Redis project data reset!")

    # Load patient information
    load_patients(args.patients)

    # Simulate incoming measurements
    replay(
        args.periodic,
        args.aperiodic,
        args.speed,
        args.max_events
    )

    # Display results
    show_top_risk()

    show_alerts()


if __name__ == "__main__":
    main()
