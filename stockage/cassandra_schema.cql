-- HealthTwin - Cassandra schema (history of vital signs)
-- The cleaned CSV keeps its "patient_id" column; it is renamed to
-- patientunitstayid at the load boundary. Vital signs are stored as doubles.
--
-- An existing vitals_by_stay table must be dropped and recreated: the
-- partition key was renamed and the numeric columns changed type.

CREATE KEYSPACE IF NOT EXISTS healthtwin
  WITH replication = {'class':'SimpleStrategy','replication_factor':1};

CREATE TABLE IF NOT EXISTS healthtwin.vitals_by_stay (
  patientunitstayid int,        -- ICU stay id (partition key)
  offset_min int,               -- minutes since ICU admission (clustering key)
  ts timestamp,                 -- simulated timestamp = 2026-01-01 + offset
  hr double,                    -- heart rate (bpm)
  rr double,                    -- respiratory rate (/min)
  spo2 double,                  -- oxygen saturation (%)
  temp double,                  -- temperature (degrees C)
  sbp double,                   -- systolic BP (mmHg)
  temp_converted boolean,       -- true if temp was converted from F to C
  invalid_fields text,          -- values dropped as impossible, '' = all ok
  PRIMARY KEY ((patientunitstayid), offset_min)
) WITH CLUSTERING ORDER BY (offset_min DESC);
