import redis

r = redis.Redis(
    host='localhost',
    port=6379,
    decode_responses=True
)

r.set("patient:123", "Healthy")

print(r.get("patient:123"))