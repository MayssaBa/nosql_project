# CHANGES_REDIS.md

This file documents every change made to the Redis module of the HealthTwin project.
Each entry has three lines: WHAT, WHY, and COURSE LINK (Redis chapter concept).

## Deleted files
- Redis/vital_loader.py: Read raw data/ files, was unused in the new architecture.
  WHY: Removed as part of cleanup - the new replay() uses a single merged CSV.
  COURSE LINK: Key design - removing redundant data paths keeps the model clean.

- Redis/risk_manager.py: Duplicate of ranking logic in mews.py, unused.
  WHY: Removed to eliminate code duplication; risk scoring is now handled in mews.py.
  COURSE LINK: Atomic INCR - the patient_risk Sorted Set is managed directly by mews.py.

- Redis/test_redis.py: Wrote a STRING under patient:123, which broke scans of patient:*.
  WHY: Removed because it interfered with patient:* scan patterns used by dashboards.
  COURSE LINK: Hash - patient hashes must follow the patient:{id} pattern.

- Redis/dashboard_app.py: Duplicate dashboard; Redis/app.py is canonical.
  WHY: Consolidated to a single dashboard entry point.
  COURSE LINK: Key design - one authoritative source per business function.

## Modified files

- Redis/main.py: Added `import sys, pathlib` + `sys.path.insert()` at top so the module
  works with `py -3 -m Redis.main` and under streamlit. Replaced inline reset logic with
  call to `reset_redis()` from redis_connection.py.

  WHY: Course requirement: modules must be runnable as `python -m Redis.main`. The reset
  logic was moved to a single function to avoid duplication.

  COURSE LINK: Key design, atomic INCR.

- Redis/app.py: Added `import sys, pathlib` + `sys.path.insert()` at top. Updated
  `redis_ok()` to catch `redis.RedisError` and `OSError` (not just ConnectionError).
  Updated Reset button to use `reset_redis()`. Updated replay/load_patient calls to use
  new signatures (single CSV, patient_id set filtering).

  WHY: Course requirement: modules must work under streamlit. Better error handling.
  COURSE LINK: Key design, error handling.

- Redis/replay.py: Removed PERIODIC_COLUMNS and APERIODIC_COLUMNS dicts. Changed signature
  from `replay(periodic_path, aperiodic_path, speed, max_events)` to
  `replay(vitals_path, speed, max_events)`. Calls `load_events(vitals_path)` only.
  Updated __main__ block consistent with new signature.

  WHY: Course requirement: single merged CSV flow. Removed old dual-path logic.
  COURSE LINK: Hash, Sorted Set.

- Redis/mews.py: Removed inline "limits" dictionaries from specifications. Now imports
  LIMITS from data_quality.py. LIMITS in data_quality.py mirror the Cassandra module
  expected ranges (respiratory_rate 4-70, temperature 25-45).

  WHY: Single source of truth for validation ranges. COURSE LINK: atomic INCR, data quality.

- Redis/data_quality.py: Updated LIMITS ranges to mirror Cassandra module:
  respiratory_rate 4-70 (was 4-80), temperature 25-45 (was 30-45). Added comment
  noting they mirror the Cassandra module and cleaning notebooks.

  WHY: Align validation ranges with the course's Cassandra design. COURSE LINK: data quality.

- Redis/alerts.py: Refactored to use MULTI/EXEC pipeline for atomic alert creation.
  Moved score_type out of reason text into dedicated hash field. Added acknowledged_at
  ISO string and ACK_TTL_SECONDS=86400 expire. build_alert_doc status is now "OPEN"
  (uppercase). Added TODO MongoDB comment. acknowledge_alert now stores
  acknowledged_at and sets TTL.

  WHY: Course requirement: MULTI/EXEC, atomic INCR, TTL. Score type separation.
  COURSE LINK: MULTI/EXEC, SET, TTL.

- Redis/dashboard_queries.py: Removed `show_patient()` and `get_patient` import (no longer
  needed by dashboards). Score type now read from hash `score_type` field instead of
  searching reason string.

  WHY: Course requirement: clean API. COURSE LINK: Hash.

- Redis/redis_connection.py: Added `socket_connect_timeout=3` and `socket_timeout=5`
  to Redis client. Broadened `check_connection()` exception handling to catch
  `redis.RedisError` and `OSError`. Added `reset_redis()` function.

  WHY: Course requirement: robust connection handling. COURSE LINK: key design.

- Redis/event.py: Fixed stale docstring example. Updated docstring to state that ts is
  SIMULATED time (2026-01-01 + offset minutes), UTC, naive. Behaviour unchanged.

  WHY: Course requirement: clear docstrings. COURSE LINK: event format.

## New files

- Redis/__init__.py: Empty file making Redis a proper Python package, enabling
  `import Redis` and `py -3 -m Redis.main` usage.

  WHY: Course requirement: package structure.

- analytics_redis.py (project root): Three analytics sections using Redis structures:
  1) ZRANGEBYSCORE patient_risk 5 +inf for HIGH+ risk count; 2) SCARD active_alerts
  + per-severity breakdown; 3) ZREVRANGE patient_risk 0 4 WITHSCORES + HGETALL for
  top 5 with vitals. Run with `py -3 analytics_redis.py`.

  WHY: Course exercise in querying Redis structures. COURSE LINK: Sorted Set, Set.

- Redis/README.md: How-to-run, files kept, key-design table, design notes.

  WHY: Course revision aid. COURSE LINK: all concepts.

- CHANGES_REDIS.md (project root): Change log for oral defense preparation.

  WHY: Oral defense preparation. COURSE LINK: all concepts.