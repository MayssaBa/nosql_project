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
MONGO_PATIENTS_COLLECTION = os.getenv("MONGO_PATIENTS_COLLECTION", "patients")
MONGO_ANALYSES_COLLECTION = os.getenv("MONGO_ANALYSES_COLLECTION", "analyses")
MONGO_ALERTS_COLLECTION = os.getenv("MONGO_ALERTS_COLLECTION", "alerts")
MONGO_ACTIONS_COLLECTION = os.getenv(
    "MONGO_ACTIONS_COLLECTION", "nurse_actions"
)

VITALS_CSV = os.getenv("VITALS_CSV", "donnees/propres/vitals_clean.csv")
PATIENTS_CSV = os.getenv("PATIENTS_CSV", "donnees/propres/patient_clean.csv")
REPLAY_SPEED = float(os.getenv("REPLAY_SPEED", "60"))

# The cleaned vitals CSV still uses "patient_id"; it is renamed to
# patientunitstayid at the load boundary. The CSV itself is not modified.
CSV_ID_COLUMN = "patient_id"

LIMITS = {
    "heart_rate": (20, 250),
    "respiratory_rate": (4, 70),
    "spo2": (50, 100),
    "temperature": (25, 45),
    "systolic_bp": (40, 300),
}

MEWS_BANDS = {
    "heart_rate": [
        ("le", 40, 2),
        ("le", 50, 1),
        ("le", 100, 0),
        ("le", 110, 1),
        ("le", 129, 2),
        ("any", None, 3),
    ],
    "respiratory_rate": [
        ("le", 8, 2),
        ("le", 14, 0),
        ("le", 20, 1),
        ("le", 29, 2),
        ("any", None, 3),
    ],
    "systolic_bp": [
        ("le", 70, 3),
        ("le", 80, 2),
        ("le", 100, 1),
        ("lt", 200, 0),
        ("any", None, 2),
    ],
    "temperature": [
        ("lt", 35, 2),
        ("lt", 38.5, 0),
        ("any", None, 2),
    ],
}

MEWS_MAX_FULL = 11
MEWS_MAX_PARTIAL = 9
MEWS_RISK_BANDS = [
    (0, "NORMAL"),
    (2, "LOW"),
    (4, "MEDIUM"),
    (6, "HIGH"),
    (None, "CRITICAL"),
]

QUALITY_PENALTY_PER_PROBLEM = 0.2

SEVERITY = {"MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
