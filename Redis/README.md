# HealthTwin Redis Protocols

## How to run

1. Start Redis: `docker compose up -d`
2. Run the main prototype: `py -3 -m Redis.main --reset --max-events 20000 --speed 0`
3. Start the Streamlit dashboard: `py -3 -m streamlit run Redis\app.py`
4. Run analytics: `py -3 analytics_redis.py`

## Files kept (Redis chapter focus)

| File | Role |
|---|---|
| `main.py` | CLI entry point: load patients, replay simulation, display top risk |
| `app.py` | Streamlit dashboard: live risk ranking, alerts, patient detail |
| `replay.py` | Event replay from CSV vitals data with MEWS scoring and alert dedup |
| `mews.py` | Adapted MEWS scoring logic with data validation limits |
| `alerts.py` | Create/acknowledge alerts using MULTI/EXEC pipelines |
| `dashboard_queries.py` | Console helpers: `show_top_risk()`, `show_alerts()` |
| `patient_manager.py` | Load/manage patient hashes in Redis |
| `redis_connection.py` | Redis client with timeouts and connection checks |
| `data_quality.py` | Validation completeness and validity percentages |
| `event.py` | Common event format shared with Cassandra & MongoDB |
| `dashboard_queries.py` | Console output helpers |
| `test_mews.py` | Unit tests for MEWS scoring |

## Key-design table

| Key | Type | TTL | Business question |
|---|---|---|---|
| `patient:{id}` | Hash | no | What is this patient's current state? |
| `patient_risk` | Sorted Set | no | Who is the most at risk? |
| `alert:{id}` | Hash | 24h after acknowledgement | What is this alert? |
| `active_alerts` | Set | no | Which alerts are still open? |
| `alert_counter` | String | no | Next alert id (atomic INCR) |
| `replay_alert_dedup` | Set | no | Was this alert already created? |

## Design notes

Redis holds the current state in RAM; history is in Cassandra; alerts/actions history will be in MongoDB. HealthTwin is an experimental prototype, not a medical device.