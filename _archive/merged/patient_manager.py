
import csv
import math
from Redis.redis_connection import r


def patient_key(patient_id):
    return f"patient:{patient_id}"

def load_patients(path="imports/mongo/patient_clean.csv", only_ids=None):
    """Create one Hash patient:{id} per ICU stay (demographics only).

    only_ids: optional set of stay ids (strings). If given, other stays are
    skipped, so Redis holds the same stays as Cassandra.
    """

    count = 0

    with open(path, "r", encoding="utf-8") as file:

        reader = csv.DictReader(file)

        for patient in reader:

            patient_id = patient["patientunitstayid"]

            # Keep only the stays that have vitals
            if only_ids is not None and patient_id not in only_ids:
                continue

            patient_data = {
                "patientunitstayid": patient_id,
                "gender": patient.get("gender", ""),
                "age": patient.get("age", ""),
                "hospitalid": patient.get("hospitalid", ""),
                "wardid": patient.get("wardid", ""),
                "unittype": patient.get("unittype", ""),
                "apacheadmissiondx": patient.get("apacheadmissiondx", ""),
            }

            # A Redis Hash cannot store empty values, so drop empty fields
            patient_data = {
                k: v for k, v in patient_data.items()
                if v is not None and str(v).strip() != ""
            }

            r.hset(patient_key(patient_id), mapping=patient_data)

            count += 1

    print(f"{count} patients loaded into Redis!")

def update_patient_vitals(patient_id, values, offset):

    key = patient_key(patient_id)

    measurements = {}

    for field, value in values.items():

        if value is None:
            continue

        try:
            if math.isnan(float(value)):
                continue
        except (TypeError, ValueError):
            continue

        measurements[field] = str(value)

    if measurements:
        measurements["last_update_offset"] = str(offset)

        r.hset(key, mapping=measurements)

    return r.hgetall(key)


def get_patient(patient_id):

    return r.hgetall(patient_key(patient_id))
