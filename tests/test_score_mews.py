from stockage.redis_etat_courant import r
from metier.qualite_donnees import validate_measurements
from metier.score_mews import calculate_adapted_mews

PID = "TEST001"

# Create a test patient with example measurements
r.hset(f"patient:{PID}", mapping={
    "heart_rate": 115,
    "systolic_bp": 95,
    "respiratory_rate": 24,
    "temperature": 38.7,
    "spo2": 93,
})

# 1. Data quality (completeness, validity, confidence)
print(validate_measurements(PID))

# 2. Score
print(calculate_adapted_mews(PID))

# 3. What was saved in Redis
print(r.hgetall(f"patient:{PID}"))

# Clean up so the test patient does not pollute the real ranking
r.delete(f"patient:{PID}")
r.zrem("patient_risk", PID)