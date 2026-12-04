-- HealthTwin - Cassandra schema (history of vital signs)
-- Columns follow the team's cleaned dataset (vitals_clean.csv).

CREATE KEYSPACE IF NOT EXISTS healthtwin
  WITH replication = {'class':'SimpleStrategy','replication_factor':1};

CREATE TABLE IF NOT EXISTS healthtwin.vitals_by_stay (
  patient_id int,          -- ICU stay id (partition key)
  offset_min int,          -- minutes since ICU admission (clustering key)
  ts timestamp,            -- simulated timestamp = 2026-01-01 + offset
  hr int,                  -- heart rate (bpm)
  rr int,                  -- respiratory rate (/min)
  spo2 int,                -- oxygen saturation (%)
  temp double,             -- temperature (degrees C)
  sbp int,                 -- systolic BP (invasive if present, else non-invasive)
  temp_converted boolean,  -- true if temp was converted from F to C
  invalid_fields text,     -- values dropped as impossible, '' = all ok
  PRIMARY KEY ((patient_id), offset_min)
) WITH CLUSTERING ORDER BY (offset_min DESC);
