
from redis_connection import r
from mews import calculate_mews

# Create a test patient with example measurements
r.hset("patient:TEST001", mapping={
    "heart_rate": 115,
    "systolic_bp": 95,
    "respiratory_rate": 24,
    "temperature": 38.7
})

# Calculate the score
result = calculate_mews("TEST001")

print(result)

# Check what was saved in Redis
print(r.hgetall("patient:TEST001"))
