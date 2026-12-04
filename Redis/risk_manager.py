
from redis_connection import r


def update_risk_score(patient_id, mews_score):

    # Add or update score fel set msortia
    r.zadd("patient_risk", {
        str(patient_id): mews_score
    })

    print(f"Patient {patient_id} risk score updated: {mews_score}")


def get_top_risk_patients(number=10):

    # t5arajlek a9wa score
    patients = r.zrevrange(
        "patient_risk",
        0,
        number - 1,
        withscores=True
    )

    return patients


def remove_patient_from_ranking(patient_id):

    r.zrem("patient_risk", str(patient_id))


if __name__ == "__main__":

    # testi data  mch score s7i7
    update_risk_score("TEST001", 2)
    update_risk_score("TEST002", 6)
    update_risk_score("TEST003", 8)
    update_risk_score("TEST004", 1)

    print("\nPatients ranked by risk:")

    patients = get_top_risk_patients()

    for patient_id, score in patients:
        print(f"Patient: {patient_id} | MEWS: {int(score)}")

    # na4af l test
    for patient_id in ["TEST001", "TEST002", "TEST003", "TEST004"]:
        remove_patient_from_ranking(patient_id)
