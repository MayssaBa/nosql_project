
import pandas as pd
from redis_connection import r


def load_vitals():

    print("Reading vital-sign datasets...")

    # Read periodic measurements
    periodic = pd.read_csv(
        "data/vitalPeriodic.csv",
        usecols=[
            "patientunitstayid",
            "observationoffset",
            "temperature",
            "sao2",
            "heartrate",
            "respiration",
            "systemicsystolic"
        ]
    )

    # Read aperiodic measurements
    aperiodic = pd.read_csv(
        "data/vitalAperiodic.csv",
        usecols=[
            "patientunitstayid",
            "observationoffset",
            "noninvasivesystolic"
        ]
    )

    # Standardize column names
    periodic = periodic.rename(columns={
        "sao2": "spo2",
        "heartrate": "heart_rate",
        "respiration": "respiratory_rate",
        "systemicsystolic": "systolic_bp"
    })

    aperiodic = aperiodic.rename(columns={
        "noninvasivesystolic": "systolic_bp"
    })

    # Combine both sources
    vitals = pd.concat(
        [periodic, aperiodic],
        ignore_index=True
    )

    # Sort measurements chronologically per patient
    vitals = vitals.sort_values(
        ["patientunitstayid", "observationoffset"]
    )

    # Keep the latest non-empty value for each measurement
    latest = vitals.groupby("patientunitstayid").last()

    count = 0

    # Store latest measurements in Redis
    for patient_id, measurements in latest.iterrows():

        key = f"patient:{patient_id}"

        # Keep only available measurements
        data = measurements.dropna().to_dict()

        if data:
            data = {
                field: str(value)
                for field, value in data.items()
            }

            r.hset(key, mapping=data)
            count += 1

    print(f"Vital signs updated for {count} patients!")


if __name__ == "__main__":
    load_vitals()
