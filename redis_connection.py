
import redis

r = redis.Redis(
    host="localhost",
    port=6379,
    decode_responses=True
)


def check_connection():
    try:
        r.ping()
        print("Connected to Redis successfully!")
        return True

    except redis.ConnectionError:
        print("Cannot connect to Redis!")
        return False
