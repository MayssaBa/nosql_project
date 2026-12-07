import os

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
ACK_TTL_SECONDS = int(os.getenv("ACK_TTL_SECONDS", "86400"))

CASSANDRA_HOSTS = tuple(
    host.strip()
    for host in os.getenv("CASSANDRA_HOSTS", "127.0.0.1").split(",")
    if host.strip()
)
CASSANDRA_PORT = int(os.getenv("CASSANDRA_PORT", "9042"))
CASSANDRA_KEYSPACE = os.getenv("CASSANDRA_KEYSPACE", "healthtwin")

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "healthtwin")
MONGO_ALERTS_COLLECTION = os.getenv("MONGO_ALERTS_COLLECTION", "alerts")
MONGO_ACTIONS_COLLECTION = os.getenv("MONGO_ACTIONS_COLLECTION", "actions")

VITALS_CSV = os.getenv("VITALS_CSV", "donnees/propres/vitals_clean.csv")
PATIENTS_CSV = os.getenv("PATIENTS_CSV", "donnees/propres/patient_clean.csv")
REPLAY_SPEED = float(os.getenv("REPLAY_SPEED", "60"))

ID_FIELD = "patientunitstayid"

LIMITS = {
    "heart_rate": (20, 250),
    "respiratory_rate": (4, 70),
    "spo2": (50, 100),
    "temperature": (25, 45),
    "systolic_bp": (40, 300),
}

SEVERITY = {"MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
