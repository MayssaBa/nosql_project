
import redis

r = redis.Redis(
    host="localhost",
    port=6379,
    decode_responses=True,
    socket_connect_timeout=3,
    socket_timeout=5
)


def check_connection():
    try:
        r.ping()
        print("Connected to Redis successfully!")
        return True

    except (redis.RedisError, OSError):
        print("Cannot connect to Redis!")
        return False


def reset_redis():
    """Reset all patient data, alerts, and ranking from Redis."""
    # Delete patient:* and alert:* keys using scan_iter
    for key in r.scan_iter("patient:*"):
        r.delete(key)
    for key in r.scan_iter("alert:*"):
        r.delete(key)

    # Delete ranking and alert management keys
    r.delete("patient_risk", "active_alerts", "alert_counter", "replay_alert_dedup")

    print("Redis project data reset!")
