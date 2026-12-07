# HealthTwin Technical Report

**Project:** HealthTwin ICU patient-monitoring prototype  
**Data source:** eICU-style CSV extracts  
**Stores:** Redis (live state/ranking/alerts), Cassandra (vital-sign history), MongoDB (planned alerts/nurse actions - not implemented)  
**Report date:** 2026-12-03  
**Scope:** Read-only analysis of the current working tree. No project source file was modified, deleted, or created except this report.

> Important current-state note: `git status` shows that the original root-level Python files (`alerts.py`, `app.py`, `main.py`, etc.) are deleted from the working tree. The current code lives in `Redis/` and `cassandra/`. Both directories are untracked in Git at the time of this report. This report documents the files that actually exist now.

---

## 1. PROJECT TREE

`.git`, `venv`, `node_modules`, and `__pycache__` are excluded.

```text
HealthTwin/
├── .gitignore
├── .vscode/
│   └── settings.json
├── HEALTHTWIN_REPORT.md              <- this report (generated)
├── cassandra/
│   ├── README.md
│   ├── cassandra_module.py
│   ├── demo_queries.py
│   ├── export_data.py
│   ├── graph_demo.py
│   ├── load_clean.py
│   ├── requirements.txt
│   ├── schema.cql
│   ├── test_idempotence.py
│   └── screenshots/
│       ├── 1_load.png
│       ├── 2_idempotence.png
│       ├── 3_demo_python.png
│       ├── 4_cqlsh_q1.png
│       ├── 5_cqlsh_q2.png
│       └── history_3154481.png
├── data/
│   ├── patient_clean.csv
│   ├── pretraitement_patient_dataset.ipynb
│   ├── pretraitement_vitalAperiodic.ipynb
│   ├── pretraitement_vitalPeriodic.ipynb
│   ├── vitalAperiodic.csv
│   ├── vitalPeriodic.csv
│   └── clean/
│       ├── CHECKSUM.txt
│       ├── selected_stays.csv
│       ├── vitalAperiodic_clean.csv
│       ├── vitalPeriodic_clean.csv
│       └── vitals_clean.csv
└── Redis/
    ├── alerts.py
    ├── app.py
    ├── dashboard_app.py
    ├── dashboard_queries.py
    ├── data_quality.py
    ├── event.py
    ├── main.py
    ├── mews.py
    ├── patient_manager.py
    ├── redis_connection.py
    ├── replay.py
    ├── requirements.txt
    ├── risk_manager.py
    ├── test_mews.py
    ├── test_redis.py
    └── vital_loader.py
```

### File-by-file description

| File | Type | What it does |
|---|---|---|
| `.gitignore` | Config | Ignores `__pycache__/`, `*.py[cod]`, `.env`, `.venv/`, `venv/`, `.vscode/`. |
| `.vscode/settings.json` | Config | Only sets `"git.ignoreLimitWarning": true`. |
| `cassandra/README.md` | Documentation | French instructions for the Cassandra module: start Docker, create schema, install requirements, load `vitals_clean.csv`, and use `VitalsStore`. |
| `cassandra/cassandra_module.py` | Module | Core Cassandra API: constants, measurement cleaning/validation, prepared CQL statements, `VitalsStore` class with insert/read/retry methods. |
| `cassandra/demo_queries.py` | Script | Prints the latest 8 measurements and the last 2 hours for one ICU stay. |
| `cassandra/export_data.py` | Script | Exports Cassandra history to CSV, either raw one-row-per-measurement or aggregated per time window; optionally joins `uniquepid` from `patient_clean.csv`. |
| `cassandra/graph_demo.py` | Script | Reads Cassandra history and saves a matplotlib PNG (`history_<patient_id>.png`) for HR, SpO2, and SBP. |
| `cassandra/load_clean.py` | Entry-point script | Loads `data/clean/vitals_clean.csv` into Cassandra in chunks of 5000 rows; re-runnable without duplicate rows. |
| `cassandra/requirements.txt` | Config | `cassandra-driver`, `pandas`, `numpy`, `matplotlib` (no pinned versions). |
| `cassandra/schema.cql` | Schema/config | Creates keyspace `healthtwin` and table `vitals_by_stay`. |
| `cassandra/test_idempotence.py` | Test script | Re-inserts existing rows to prove that identical primary keys do not create duplicates; also tests overwrite semantics. |
| `cassandra/screenshots/*.png` | Data/artifact | Screenshots used as evidence in the Cassandra README/plan (load, idempotence, demo queries, cqlsh queries, history graph). |
| `data/patient_clean.csv` | Data | Cleaned eICU patient/ICU-stay table, 2520 rows. |
| `data/pretraitement_patient_dataset.ipynb` | Notebook | Cleaning/exploration notebook for the patient table; produces `patient_clean.csv`. |
| `data/pretraitement_vitalPeriodic.ipynb` | Notebook | Cleans `vitalPeriodic.csv`, selects 200 candidate stays, applies limits and duplicate handling; produces `vitalPeriodic_clean.csv` and `selected_stays.csv`. |
| `data/pretraitement_vitalAperiodic.ipynb` | Notebook | Cleans `vitalAperiodic.csv`, merges it with periodic data, creates `ts`, and produces `vitals_clean.csv` plus `CHECKSUM.txt`. |
| `data/vitalPeriodic.csv` | Data (raw) | Raw periodic vital signs, 1,634,960 rows. |
| `data/vitalAperiodic.csv` | Data (raw) | Raw aperiodic blood-pressure measurements, 274,088 rows. |
| `data/clean/CHECKSUM.txt` | Data/checksum | Records row count, stay count, and SHA-256 of `vitals_clean.csv`; the SHA-256 currently matches the file. |
| `data/clean/selected_stays.csv` | Data | 177 selected ICU stay IDs used by both cleaning notebooks. |
| `data/clean/vitalPeriodic_clean.csv` | Data | Cleaned periodic subset, 67,606 rows. |
| `data/clean/vitalAperiodic_clean.csv` | Data | Cleaned aperiodic subset, 10,831 rows. |
| `data/clean/vitals_clean.csv` | Data | Final merged clean dataset, 76,321 rows, 177 stays; this is the Cassandra load input. |
| `Redis/alerts.py` | Module | Alert reason detection, Redis alert creation (`create_alert`), MongoDB-friendly document builder (`build_alert_doc`), active-alert reads, acknowledgement. |
| `Redis/app.py` | Entry-point dashboard | Streamlit dashboard: ranking, active alerts, patient detail; can run replay/reset from sidebar. |
| `Redis/dashboard_app.py` | Entry-point dashboard | Alternate Streamlit dashboard with a different layout/theme; scans all Redis patient hashes and displays ranking/alerts/details. |
| `Redis/dashboard_queries.py` | Module/CLI helper | Text-mode printing of top-risk patients, active alerts, and one patient. |
| `Redis/data_quality.py` | Module | Validates Redis vitals, computes completeness/validity/confidence/quality, writes them back to the patient hash. |
| `Redis/event.py` | Module | Defines the common event dict, `SIM_START`, offset-to-timestamp conversion, and JSON serialization. |
| `Redis/main.py` | Entry-point CLI | Parses arguments, checks Redis, optionally resets Redis keys, loads patients, runs replay, prints results. |
| `Redis/mews.py` | Module | Computes the adapted 4-parameter MEWS score, risk level, score type, and writes score fields + `patient_risk` sorted set. |
| `Redis/patient_manager.py` | Module | Patient key convention, loading patient demographics, updating latest vitals, reading a patient hash. |
| `Redis/redis_connection.py` | Module/config | Creates the global Redis client (`localhost:6379`, `decode_responses=True`) and `check_connection()`. |
| `Redis/replay.py` | Module/script | Reads raw CSVs, merges periodic/aperiodic events, replays them, calls quality/MEWS/alert functions, and contains the MongoDB TODO. |
| `Redis/requirements.txt` | Config | `streamlit>=1.37`, `pandas`, `redis` (only Streamlit has a minimum version). |
| `Redis/risk_manager.py` | Module | Standalone helpers to add/get/remove patients from `patient_risk`; not used by the main pipeline. |
| `Redis/test_mews.py` | Test script | Manual Redis integration test: writes `TEST001`, runs validation + MEWS, prints hash, deletes the test patient. |
| `Redis/test_redis.py` | Test script | Minimal Redis smoke test: `SET patient:123 "Healthy"` then `GET`; leaves a string-valued `patient:123` key behind. |
| `Redis/vital_loader.py` | Module/script | Loads the latest non-empty vital per patient from raw CSVs into Redis; not called by `main.py`. |
| `HEALTHTWIN_REPORT.md` | Documentation | This report. |

---

## 2. HOW TO RUN

### 2.1 Current repository gaps

- There is **no `docker-compose.yml` / `compose.yaml` / `Dockerfile`** anywhere in the repository. `cassandra/README.md` says `docker compose up -d`, but the compose file is **NOT FOUND**.
- There is **no root `requirements.txt`** in the current working tree. It exists in Git history at `HEAD` with the same content as `Redis/requirements.txt`.
- There is **no `.env` file** and no code reading environment variables.
- `python` is not on this machine's PATH; `py -3` works (Python 3.13.2). The Cassandra README recommends Python 3.10/3.11 64-bit.

The commands below are the real commands needed to satisfy the defaults in the code. Commands marked "not provided by repo" are generic Docker commands, because the repository has no compose file.

### 2.2 Start order

Run everything from the project root:

```powershell
cd C:\Users\Utilisateur\Desktop\HealthTwin
```

1. **Start Redis** (port 6379; container name from the dashboard message is `healthtwin-redis`):

```powershell
docker run -d --name healthtwin-redis -p 6379:6379 redis:7
```

2. **Start Cassandra** (port 9042; README expects container name `cass`):

```powershell
docker run -d --name cass -p 9042:9042 cassandra:4
```

Wait until Cassandra is ready:

```powershell
docker logs cass
# wait for "Startup complete"
```

3. **Create the Cassandra schema**:

```powershell
Get-Content cassandra\schema.cql | docker exec -i cass cqlsh
```

The README's Bash equivalent is:

```bash
docker exec -i cass cqlsh < schema.cql
```

4. **Install Python packages**:

```powershell
py -3 -m pip install -r Redis\requirements.txt
py -3 -m pip install -r cassandra\requirements.txt
```

5. **Load the clean history into Cassandra**:

```powershell
py -3 cassandra\load_clean.py data\clean\vitals_clean.csv
```

Expected summary: 76,321 rows, 177 stays; re-running must not increase row counts.

6. **Load patients and replay events into Redis** (from project root so the relative `data/...` paths work):

```powershell
py -3 Redis\main.py --max-events 1000 --speed 0
```

Useful variants:

```powershell
py -3 Redis\main.py --reset --max-events 5000 --speed 0
py -3 Redis\main.py --periodic data\vitalPeriodic.csv --aperiodic data\vitalAperiodic.csv --speed 60
```

`--speed 0` means do not sleep between events. `--speed 60` means 60 simulated minutes per real second, because `replay.py` sleeps `elapsed_minutes * 60 / speed`.

> Warning observed during this audit: if Redis is unreachable, `Redis/main.py` and `Redis/replay.py` produced no output and were still running after 30 seconds. `redis_connection.py` creates a client with no `socket_connect_timeout`, and `check_connection()` catches only `redis.ConnectionError`. Use a live Redis or kill the command manually.

7. **Start the dashboard** (two alternatives exist):

```powershell
py -3 -m streamlit run Redis\app.py
```

or:

```powershell
py -3 -m streamlit run Redis\dashboard_app.py
```

8. **MongoDB**: no start command, connection code, URI, database, or collection exists. **NOT FOUND.** The only MongoDB-related code is `build_alert_doc()` and the TODO at `Redis/replay.py:187`.

### 2.3 Dependencies and observed versions

| File | Declared requirement | Observed in this environment |
|---|---|---|
| `Redis/requirements.txt` | `streamlit>=1.37` | 1.67.0 |
| `Redis/requirements.txt` | `pandas` (unpinned) | 3.0.1 |
| `Redis/requirements.txt` | `redis` (unpinned) | 8.1.0 |
| `cassandra/requirements.txt` | `cassandra-driver` (unpinned) | **NOT INSTALLED** (`import cassandra.cluster` fails) |
| `cassandra/requirements.txt` | `pandas` (unpinned) | 3.0.1 |
| `cassandra/requirements.txt` | `numpy` (unpinned) | 2.4.2 |
| `cassandra/requirements.txt` | `matplotlib` (unpinned) | 3.10.8 |

Python standard-library imports: `argparse`, `csv`, `json`, `time`, `math`, `datetime`, `sys`, `hashlib`.

### 2.4 Environment variables, hosts, ports, keyspace, credentials

| Item | Value in code | Source |
|---|---|---|
| Redis host | `localhost` | `Redis/redis_connection.py:5` |
| Redis port | `6379` | `Redis/redis_connection.py:6` |
| Redis DB | default `0` (not specified) | `redis.Redis(...)` defaults |
| Redis password/TLS | none | no auth arguments |
| Cassandra host | `127.0.0.1` | `cassandra/cassandra_module.py:117` |
| Cassandra port | `9042` | same line |
| Cassandra keyspace | `healthtwin` | `cassandra/cassandra_module.py:117`, `schema.cql:4` |
| Cassandra protocol | `4` | line 123 |
| Cassandra auth | none | no auth provider |
| MongoDB host/port/URI | **NOT FOUND** | no MongoDB code |
| MongoDB database/collection names | **NOT FOUND** | no MongoDB code |
| Environment variable names | **NOT FOUND** (no `os.getenv`, `os.environ`, or `.env` use) | grep result |
| Credentials location | **NOT FOUND** | no credentials are used |
| Docker container names | Redis suggested `healthtwin-redis`; Cassandra `cass` | dashboard message; `cassandra/README.md` |

No secrets are printed or stored by the code.

---

## 3. DATA FILES

### 3.1 Row counts

| File | Rows (excluding header) | Stays/patients | Notes |
|---|---:|---:|---|
| `data/patient_clean.csv` | 2,520 | 2,520 ICU stays, 1,841 unique patients | Clean patient table |
| `data/vitalPeriodic.csv` | 1,634,960 | 2,375 | Raw periodic vitals |
| `data/vitalAperiodic.csv` | 274,088 | 2,331 | Raw aperiodic BP |
| `data/clean/vitalPeriodic_clean.csv` | 67,606 | 177 | Clean periodic subset |
| `data/clean/vitalAperiodic_clean.csv` | 10,831 | 174 | Clean aperiodic subset |
| `data/clean/vitals_clean.csv` | 76,321 | 177 | Final merged Cassandra input |
| `data/clean/selected_stays.csv` | 177 | 177 | Selected ICU stay IDs |
| `data/clean/CHECKSUM.txt` | 3 text lines | - | `rows=76321`, `stays=177`, SHA-256 |

The notebooks are not tabular data files. `CHECKSUM.txt` is a checksum manifest, not a dataset.

### 3.2 `data/patient_clean.csv`

- **Path:** `data/patient_clean.csv`
- **Rows:** 2,520
- **Columns and pandas types:**

| Column | Type | Meaning |
|---|---|---|
| `patientunitstayid` | int64 | ICU stay ID, the main key used everywhere as `patient_id` |
| `patienthealthsystemstayid` | int64 | Hospital-level stay ID |
| `gender` | string | Patient gender |
| `age` | float64 | Age; `>89` was top-coded to 90; 4 missing values |
| `hospitalid` | int64 | Hospital identifier |
| `wardid` | int64 | Ward identifier |
| `apacheadmissiondx` | string | APACHE admission diagnosis |
| `admissionheight` | float64 | Height in cm |
| `hospitaladmitoffset` | int64 | Minutes from hospital admission to ICU admission (can be negative) |
| `hospitaldischargeoffset` | int64 | Minutes from hospital admission to hospital discharge |
| `hospitaldischargestatus` | string | `Alive` / `Expired` |
| `unittype` | string | ICU unit type (MICU, SICU, etc.) |
| `unitadmitsource` | string | Where the patient came from |
| `unitvisitnumber` | int64 | Visit number |
| `unitstaytype` | string | Admission/stepdown/other |
| `admissionweight` | float64 | Weight in kg |
| `unitdischargeoffset` | int64 | Minutes from ICU admission to ICU discharge |
| `unitdischargestatus` | string | ICU discharge status |
| `uniquepid` | string | Unique patient ID, format like `002-1039`; one patient can have several ICU stays |
| `age_top_coded` | bool | True when the original age was `> 89` and replaced by 90 |

- **5 sample rows:**

```csv
patientunitstayid,patienthealthsystemstayid,gender,age,hospitalid,wardid,apacheadmissiondx,admissionheight,hospitaladmitoffset,hospitaldischargeoffset,hospitaldischargestatus,unittype,unitadmitsource,unitvisitnumber,unitstaytype,admissionweight,unitdischargeoffset,unitdischargestatus,uniquepid,age_top_coded
141764,129391,Female,87.0,59,91,,157.5,-2258,366,Alive,Med-Surg ICU,ICU to SDU,2,stepdown/other,,344,Alive,002-1039,False
141765,129391,Female,87.0,59,91,"Rhythm disturbance (atrial, supraventricular)",157.5,-8,2616,Alive,Med-Surg ICU,Emergency Department,1,admit,46.5,2250,Alive,002-1039,False
143870,131022,Male,76.0,68,103,"Endarterectomy, carotid",167.0,-1,1218,Alive,SICU,Operating Room,1,admit,77.5,793,Alive,002-12289,False
144815,131736,Female,34.0,56,82,"Overdose, other toxin, poison or drug",172.7,-23,1138,Alive,Med-Surg ICU,Emergency Department,1,admit,60.3,1121,Alive,002-1116,False
145427,132209,Male,61.0,68,103,"GI perforation/rupture, surgery for",177.8,-10,5263,Alive,SICU,Operating Room,1,admit,91.7,1369,Alive,002-12243,False
```

### 3.3 `data/vitalPeriodic.csv`

- **Path:** `data/vitalPeriodic.csv`
- **Rows:** 1,634,960
- **Columns and types:**

| Column | Type | Meaning |
|---|---|---|
| `vitalperiodicid` | int64 | Row identifier |
| `patientunitstayid` | int64 | ICU stay ID |
| `observationoffset` | int64 | Minutes since ICU admission; can be negative (before ICU admission); range in raw file: -2843 to 66,473 |
| `temperature` | float64 | Temperature in °C |
| `sao2` | float64 | Oxygen saturation in % |
| `heartrate` | float64 | Heart rate in bpm |
| `respiration` | float64 | Respiratory rate per minute |
| `cvp` | float64 | Central venous pressure |
| `etco2` | float64 | End-tidal CO2 |
| `systemicsystolic` | float64 | Invasive systemic systolic BP |
| `systemicdiastolic` | float64 | Invasive systemic diastolic BP |
| `systemicmean` | float64 | Invasive systemic mean BP |
| `pasystolic` | float64 | Pulmonary artery systolic pressure |
| `padiastolic` | float64 | Pulmonary artery diastolic pressure |
| `pamean` | float64 | Pulmonary artery mean pressure |
| `st1` | float64 | ECG ST segment 1 |
| `st2` | float64 | ECG ST segment 2 |
| `st3` | float64 | ECG ST segment 3 |
| `icp` | float64 | Intracranial pressure |

- **5 sample rows:**

```csv
vitalperiodicid,patientunitstayid,observationoffset,temperature,sao2,heartrate,respiration,cvp,etco2,systemicsystolic,systemicdiastolic,systemicmean,pasystolic,padiastolic,pamean,st1,st2,st3,icp
29524122,141765,1179,,,82,,,,,,,,,,,,
29557845,141765,189,,97.0,76,30.0,,,,,,,,,,,,
29524442,141765,1169,,,84,,,,,,,,,,,,
29513052,141765,1534,,,92,,,,,,,,,,,,
29524600,141765,1164,,,86,,,,,,,,,,,,
```

### 3.4 `data/vitalAperiodic.csv`

- **Path:** `data/vitalAperiodic.csv`
- **Rows:** 274,088
- **Columns and types:**

| Column | Type | Meaning |
|---|---|---|
| `vitalaperiodicid` | int64 | Row identifier |
| `patientunitstayid` | int64 | ICU stay ID |
| `observationoffset` | int64 | Minutes since ICU admission; range in raw file: -2845 to 66,423 |
| `noninvasivesystolic` | float64 | Non-invasive systolic BP |
| `noninvasivediastolic` | float64 | Non-invasive diastolic BP |
| `noninvasivemean` | float64 | Non-invasive mean BP |
| `paop` | float64 | Pulmonary artery occlusion pressure |
| `cardiacoutput` | float64 | Cardiac output |
| `cardiacinput` | float64 | Cardiac input |
| `svr` | float64 | Systemic vascular resistance |
| `svri` | float64 | Systemic vascular resistance index |
| `pvr` | float64 | Pulmonary vascular resistance |
| `pvri` | float64 | Pulmonary vascular resistance index |

- **5 sample rows:**

```csv
vitalaperiodicid,patientunitstayid,observationoffset,noninvasivesystolic,noninvasivediastolic,noninvasivemean,paop,cardiacoutput,cardiacinput,svr,svri,pvr,pvri
3661418,141764,81,171,90,116,,,,,,
3661424,141764,334,153,78,103,,,,,,
3661417,141764,77,176,87,107,,,,,,
3661419,141764,165,173,106,128,,,,,,
3661421,141764,255,182,103,133,,,,,,
```

### 3.5 `data/clean/vitals_clean.csv`

- **Path:** `data/clean/vitals_clean.csv`
- **Rows:** 76,321; **stays:** 177; **offset range:** 0 to 2,880 minutes (48 hours)
- **Columns and types:**

| Column | Type | Meaning |
|---|---|---|
| `patient_id` | int64 | ICU stay ID (`patientunitstayid`) |
| `offset_min` | int64 | Minutes since ICU admission, 0 to 2,880 in this file |
| `ts` | string in CSV | Simulated timestamp `YYYY-MM-DD HH:MM:SS`, equal to `2026-01-01 00:00:00 + offset_min`; no timezone |
| `hr` | float64 | Heart rate |
| `rr` | float64 | Respiratory rate |
| `spo2` | float64 | Oxygen saturation |
| `temp` | float64 | Temperature in °C; 70,010 missing values |
| `sbp` | float64 | Systolic BP: invasive if present, else non-invasive |
| `temp_converted` | bool | True if temperature was converted from °F to °C |
| `invalid_fields` | string | Comma-separated dropped fields; empty/NaN means all values were valid |

- **5 sample rows:**

```csv
patient_id,offset_min,ts,hr,rr,spo2,temp,sbp,temp_converted,invalid_fields
153972,0,2026-01-01 00:00:00,,,,,133.0,False,
153972,5,2026-01-01 00:05:00,74.0,,98.0,,,False,
153972,10,2026-01-01 00:10:00,74.0,,97.0,,,False,
153972,15,2026-01-01 00:15:00,76.0,,96.0,,,False,
153972,20,2026-01-01 00:20:00,78.0,,98.0,,,False,
```

- Quality statistics: 2,324 rows have all four MEWS inputs (`hr`, `rr`, `sbp`, `temp`); 10,780 rows have the three non-temperature inputs; 1,075 rows have at least one non-empty `invalid_fields`; `temp_converted=True` for 535 rows.

### 3.6 `data/clean/vitalPeriodic_clean.csv`

- **Path:** `data/clean/vitalPeriodic_clean.csv`
- **Rows:** 67,606; **stays:** 177; **offset range:** 0 to 2,880
- **Columns and types:** `patient_id` int64, `offset_min` int64, `hr` float64, `rr` float64, `spo2` float64, `temp` float64, `sbp_inv` float64 (invasive systolic BP), `temp_converted` bool, `invalid_fields` string.

```csv
patient_id,offset_min,hr,rr,spo2,temp,sbp_inv,temp_converted,invalid_fields
153972,5,74.0,,98.0,,,False,
153972,10,74.0,,97.0,,,False,
153972,15,76.0,,96.0,,,False,
153972,20,78.0,,98.0,,,False,
153972,25,76.0,,97.0,,,False,
```

### 3.7 `data/clean/vitalAperiodic_clean.csv`

- **Path:** `data/clean/vitalAperiodic_clean.csv`
- **Rows:** 10,831; **stays:** 174; **offset range:** 0 to 2,879
- **Columns and types:** `patient_id` int64, `offset_min` int64, `sbp_noninv` float64 (non-invasive systolic BP), `sbp_noninv_invalid` bool (true if the value was dropped as impossible).

```csv
patient_id,offset_min,sbp_noninv,sbp_noninv_invalid
153972,0,133.0,False
153972,38,135.0,False
153972,53,122.0,False
153972,68,126.0,False
153972,186,108.0,False
```

### 3.8 `data/clean/selected_stays.csv`

- **Path:** `data/clean/selected_stays.csv`
- **Rows:** 177
- **Column:** `patient_id` int64 (ICU stay ID).

```csv
patient_id
153972
169974
178858
181907
186085
```

### 3.9 `data/clean/CHECKSUM.txt`

Three lines:

```text
rows=76321
stays=177
sha256=01c61475d5aa2416dd8d96d951106a973a875d25641529dd0779e1ebc734d0db
```

The SHA-256 was recomputed during this audit and matches the current `vitals_clean.csv`.

### 3.10 Patient/stay identifier and timestamp rules

| Item | Fact |
|---|---|
| Patient/stay ID column | `patientunitstayid` in raw CSVs; renamed `patient_id` in clean CSVs and Cassandra; `patient_id` in events |
| ID type | Integer (`int64` in pandas, `int` in Cassandra/event, string only in Redis keys/hash values/ranking members) |
| Unique patient ID | `uniquepid` is a **string** such as `002-1039`; it is not used by the Redis/Cassandra pipeline |
| Raw timestamp | `observationoffset` / `offset_min`: integer minutes since ICU admission, can be negative; no timezone |
| Clean timestamp | `ts`: string `YYYY-MM-DD HH:MM:SS`; generated as `2026-01-01 00:00:00 + offset_min`; naive, **no timezone offset in the value** |
| Event timestamp | `ts`: string `YYYY-MM-DDTHH:MM:SS` from Python `datetime.isoformat()`; also naive, no timezone |
| Cassandra timestamp | CQL type `timestamp`; schema comment says `simulated timestamp = 2026-01-01 + offset` and module docstring says UTC, but Python values are naive `datetime` objects |
| MongoDB-ready timestamp | `datetime.fromisoformat(event["ts"])`, i.e. a naive Python `datetime`; no timezone is attached |

---

## 4. REDIS MODULE

### 4.1 Connection

`Redis/redis_connection.py:4-8`:

```python
r = redis.Redis(
    host="localhost",
    port=6379,
    decode_responses=True
)
```

Because `decode_responses=True`, every value read back is a string, even if it was written as an int/float.

### 4.2 Redis key patterns

| Key pattern | Redis type | Fields / members | Example | Written by |
|---|---|---|---|---|
| `patient:{patient_id}` | Hash | Demographics + latest vitals + quality + score fields | `patient:141168` | `patient_manager.load_patients`, `update_patient_vitals`, `vital_loader.load_vitals`, `data_quality.validate_measurements`, `mews.calculate_adapted_mews` |
| `patient_risk` | Sorted set (zset) | Member = patient ID as string; score = normalized score (float) | member `"141168"`, score `7.0` | `mews.calculate_adapted_mews`, `risk_manager.update_risk_score` |
| `alert:{alert_id}` | Hash | Alert fields | `alert:42` | `alerts.create_alert` |
| `active_alerts` | Set | Alert IDs as strings | `{"1", "2", "42"}` | `alerts.create_alert`, `alerts.acknowledge_alert` |
| `alert_counter` | String | Integer counter, incremented atomically | `"42"` | `alerts.create_alert` |
| `replay_alert_dedup` | Set | Fingerprints of alerts already created | `"141168|95|CRITICAL|FULL|7"` | `replay.replay` |
| `patient:123` | String (anomaly) | Created by `test_redis.py`; not a hash | `"Healthy"` | `test_redis.py` only |

Example `patient:{id}` hash after a replay event (values are all strings because of `decode_responses=True`):

```json
{
  "patientunitstayid": "141168",
  "gender": "Male",
  "age": "64",
  "hospitalid": "59",
  "wardid": "91",
  "unittype": "MICU",
  "apacheadmissiondx": "Sepsis",
  "heart_rate": "112",
  "respiratory_rate": "24",
  "spo2": "93",
  "systolic_bp": "98",
  "temperature": "38.6",
  "last_update_offset": "95",
  "data_completeness_pct": "100.0",
  "data_validity_pct": "100.0",
  "valid_count": "5",
  "missing_fields": "",
  "invalid_fields": "",
  "confidence": "1.0",
  "quality": "ok",
  "adapted_mews_score": "7",
  "normalized_risk_score": "7.0",
  "risk_level": "CRITICAL",
  "score_type": "FULL",
  "score_usable": "true",
  "score_complete": "true",
  "score_missing_fields": "",
  "score_invalid_fields": "",
  "score_inputs_count": "4",
  "score_method": "adapted_4_parameter_project_score"
}
```

Example `alert:{id}` hash:

```json
{
  "alert_id": "42",
  "patient_id": "141168",
  "mews": "7",
  "severity": "CRITICAL",
  "reason": "High temperature, High heart rate, Rapid respiration, Low systolic blood pressure",
  "score_type": "FULL",
  "acknowledged": "false"
}
```

### 4.3 Every Redis command/function call

All paths are relative to the project root.

| File:line | Redis call | Plain-language explanation |
|---|---|---|
| `Redis/redis_connection.py:4-8` | `redis.Redis(host, port, decode_responses=True)` | Creates the global Redis client; not a command by itself. |
| `Redis/redis_connection.py:13` | `r.ping()` | Tests whether Redis answers. |
| `Redis/patient_manager.py:40` | `r.hset(patient_key(patient_id), mapping=patient_data)` | Creates/updates the patient hash with demographics (one HSET with several fields). |
| `Redis/patient_manager.py:69` | `r.hset(key, mapping=measurements)` | Stores the latest non-NaN vitals and `last_update_offset` in the patient hash. |
| `Redis/patient_manager.py:71` | `r.hgetall(key)` | Reads the whole patient hash after updating vitals. |
| `Redis/patient_manager.py:76` | `r.hgetall(patient_key(patient_id))` | Reads one patient hash for callers. |
| `Redis/data_quality.py:20` | `r.hgetall(key)` | Reads vitals before quality checks. |
| `Redis/data_quality.py:77` | `r.hset(key, mapping=result)` | Writes completeness, validity, confidence, quality, and field lists back to the patient hash. |
| `Redis/mews.py:8` | `r.hgetall(key)` | Reads vitals + quality to compute the score. |
| `Redis/mews.py:151` | `r.hset(key, mapping=result)` | Writes all score fields into the patient hash. |
| `Redis/mews.py:154` | `r.zadd("patient_risk", {str(patient_id): normalized_score})` | Adds/updates the patient's ranking score in the sorted set. |
| `Redis/mews.py:158` | `r.zrem("patient_risk", str(patient_id))` | Removes the patient from the ranking when the score is not usable. |
| `Redis/alerts.py:52` | `r.incr("alert_counter")` | Atomically increments and returns the next alert ID. |
| `Redis/alerts.py:60` | `r.hset(key, mapping={...})` | Creates the alert hash with ID, patient, MEWS, severity, reason, score type, acknowledged flag. |
| `Redis/alerts.py:70` | `r.sadd("active_alerts", alert_id)` | Adds the alert ID to the active-alert set. |
| `Redis/alerts.py:104` | `r.smembers("active_alerts")` | Reads all active alert IDs. |
| `Redis/alerts.py:110` | `r.hgetall(f"alert:{alert_id}")` | Reads one alert hash. |
| `Redis/alerts.py:122` | `r.exists(key)` | Checks whether the alert hash exists before acknowledging. |
| `Redis/alerts.py:126` | `r.hset(key, "acknowledged", "true")` | Marks the alert acknowledged in its hash. |
| `Redis/alerts.py:128` | `r.srem("active_alerts", str(alert_id))` | Removes the alert from the active-alert set. |
| `Redis/replay.py:162` | `r.sismember(ALERT_DEDUP_KEY, fingerprint)` | Checks whether this exact event already produced an alert. |
| `Redis/replay.py:166` | `r.hgetall(f"patient:{patient_id}")` | Reads the patient hash to build the common event and reasons. |
| `Redis/replay.py:190` | `r.sadd(ALERT_DEDUP_KEY, fingerprint)` | Permanently remembers this event's alert fingerprint. |
| `Redis/main.py:58` | `r.scan_iter("patient:*")` | Iterates over patient keys for reset. |
| `Redis/main.py:59` | `r.delete(key)` | Deletes each patient key during reset. |
| `Redis/main.py:61` | `r.scan_iter("alert:*")` | Iterates over alert keys for reset. |
| `Redis/main.py:62` | `r.delete(key)` | Deletes each alert key during reset. |
| `Redis/main.py:64-68` | `r.delete("patient_risk", "active_alerts", "alert_counter")` | Deletes the ranking, active-alert set, and counter. It does **not** delete `replay_alert_dedup`. |
| `Redis/app.py:40` | `r.ping()` | Dashboard connection check. |
| `Redis/app.py:55` | `r.zrevrange("patient_risk", 0, end, withscores=True)` | Reads the highest-risk patients, highest score first. |
| `Redis/app.py:58` | `r.pipeline()` | Starts a pipeline to batch hash reads. |
| `Redis/app.py:60` | `pipe.hgetall(f"patient:{pid}")` | Queues one patient hash read per ranked ID. |
| `Redis/app.py:61` | `pipe.execute()` | Sends all queued reads in one round trip. |
| `Redis/app.py:123` | `r.scan_iter(pattern)` | Iterates over `patient:*` and `alert:*` for reset. |
| `Redis/app.py:124` | `r.delete(key)` | Deletes each matching key. |
| `Redis/app.py:125` | `r.delete("patient_risk", "active_alerts", "alert_counter", "replay_alert_dedup")` | Full Redis reset, including dedup set. |
| `Redis/dashboard_queries.py:9` | `r.zrevrange("patient_risk", 0, number - 1, withscores=True)` | Reads the top-N ranking for CLI display. |
| `Redis/dashboard_queries.py:24` | `r.hgetall(f"patient:{patient_id}")` | Reads each top patient's details. |
| `Redis/dashboard_app.py:48` | `r.scan_iter("patient:*", count=500)` | Scans all patient keys for the alternate dashboard. |
| `Redis/dashboard_app.py:50` | `r.hgetall(key)` | Reads each patient hash. |
| `Redis/dashboard_app.py:54` | `r.zscore("patient_risk", patient_id)` | Reads that patient's ranking score. |
| `Redis/dashboard_app.py:90` | `r.ping()` | Dashboard connection check. |
| `Redis/dashboard_app.py:220` | `r.hgetall(f"patient:{lookup_id.strip()}")` | Reads a searched patient's details. |
| `Redis/dashboard_app.py:224` | `r.zscore("patient_risk", lookup_id.strip())` | Reads the searched patient's ranking score. |
| `Redis/vital_loader.py:76` | `r.hset(key, mapping=data)` | Stores latest non-empty vitals per patient (not used by `main.py`). |
| `Redis/risk_manager.py:8` | `r.zadd("patient_risk", {str(patient_id): mews_score})` | Standalone ranking update helper. |
| `Redis/risk_manager.py:18` | `r.zrevrange("patient_risk", 0, number - 1, withscores=True)` | Standalone top-risk read helper. |
| `Redis/risk_manager.py:30` | `r.zrem("patient_risk", str(patient_id))` | Standalone ranking removal helper. |
| `Redis/test_mews.py:8` | `r.hset(f"patient:{PID}", mapping={...})` | Creates test patient `TEST001`. |
| `Redis/test_mews.py:23` | `r.hgetall(f"patient:{PID}")` | Prints the test patient's resulting hash. |
| `Redis/test_mews.py:26` | `r.delete(f"patient:{PID}")` | Deletes the test patient. |
| `Redis/test_mews.py:27` | `r.zrem("patient_risk", PID)` | Removes the test patient from the ranking. |
| `Redis/test_redis.py:9` | `r.set("patient:123", "Healthy")` | Minimal smoke-test write; creates a **string** under a `patient:*` key. |
| `Redis/test_redis.py:11` | `r.get("patient:123")` | Minimal smoke-test read. |

No `expire`, `ttl`, `setex`, `pexpire`, `hdel`, or other expiry/deletion commands exist anywhere in the project.

### 4.4 Public Python functions in the Redis code

| File:function | Parameters | Returns | Callers |
|---|---|---|---|
| `redis_connection.check_connection()` | none | `True`/`False` | `main.main` line 53, `replay.replay` line 89 |
| `patient_manager.patient_key(patient_id)` | patient ID | `"patient:{patient_id}"` | `mews`, `data_quality`, `patient_manager` |
| `patient_manager.load_patients(path="data/patient_clean.csv")` | CSV path | `None` (prints count) | `main.main` line 73, `app.py` line 133 |
| `patient_manager.update_patient_vitals(patient_id, values, offset)` | ID, vitals dict, offset | patient hash dict | `replay.replay` line 126 |
| `patient_manager.get_patient(patient_id)` | ID | patient hash dict | `app.py`, `dashboard_queries.show_patient` |
| `vital_loader.load_vitals()` | none | `None` (prints count) | only `vital_loader.__main__` |
| `data_quality.validate_measurements(patient_id)` | ID | result dict | `replay.replay` line 133, `test_mews.py` |
| `mews.calculate_adapted_mews(patient_id)` | ID | score result dict | `replay.replay` line 136, `test_mews.py` |
| `alerts.alert_reason(patient)` | patient hash dict | list of reason strings | `replay.replay` line 174 |
| `alerts.create_alert(patient_id, mews_score, severity, reasons, score_type="FULL")` | ID, score, level, reasons list, type | alert ID string | `replay.replay` line 176 |
| `alerts.build_alert_doc(alert_id, event, reasons)` | Redis alert ID, event dict, reasons | MongoDB-ready dict | `replay.replay` line 185; otherwise unused |
| `alerts.get_active_alerts()` | none | list of alert hash dicts | `app.py`, `dashboard_app.py`, `dashboard_queries.show_alerts` |
| `alerts.acknowledge_alert(alert_id)` | alert ID | `True`/`False` | `app.py`, `dashboard_app.py` |
| `event.offset_to_ts(offset)` | minutes | naive ISO timestamp string | `event.build_event` line 60 |
| `event.build_event(patient_id, offset, patient_hash)` | ID, offset, patient hash | event dict | `replay.replay` line 171 |
| `event.event_to_json(event)` | event dict | JSON string | only `event.__main__` |
| `risk_manager.update_risk_score(patient_id, mews_score)` | ID, score | `None` (prints) | only `risk_manager.__main__` |
| `risk_manager.get_top_risk_patients(number=10)` | N | list of `(member, score)` | only `risk_manager.__main__` |
| `risk_manager.remove_patient_from_ranking(patient_id)` | ID | `None` | only `risk_manager.__main__` |
| `dashboard_queries.show_top_risk(number=10)` | N | list of `(member, score)` | `main.main` line 84 |
| `dashboard_queries.show_alerts()` | none | list of alert dicts | `main.main` line 86 |
| `dashboard_queries.show_patient(patient_id)` | ID | patient dict or `None` | no caller in repo |
| `main.main()` | none | `None` | `__main__` |
| `replay.load_events(periodic_path, aperiodic_path)` | two CSV paths | pandas DataFrame | `replay.replay` line 92 |
| `replay.replay(periodic_path, aperiodic_path, speed=60, max_events=None)` | paths, speed, cap | `None` (prints counts) | `main.main` line 76, `app.py` line 134, `replay.__main__` |
| `app.redis_ok()` | none | `True` or `False` | dashboard code |
| `app.badge(level)` | level string | HTML span string | dashboard code |
| `app.fetch_ranking(limit=None)` | limit | pandas DataFrame | dashboard code |
| `app.style_levels(df)` | DataFrame | styled DataFrame | dashboard code |
| `app.dashboard()` | none | `None` | called at end of `app.py` |
| `dashboard_app.get_patients()` | none | list of row dicts | dashboard code |
| `dashboard_app.get_alerts()` | none | list of alert dicts | dashboard code |
| `dashboard_app.numeric_column(frame, name)` | DataFrame, column | DataFrame | dashboard code |

### 4.5 TTL/expiry and risk ranking

- **TTL/expiry:** none. No key ever expires automatically. Redis grows until `--reset` / dashboard Reset deletes keys.
- **Risk ranking:** `patient_risk` is a Redis sorted set. The member is `str(patient_id)`; the score is `normalized_score` from `calculate_adapted_mews`:
  - FULL score: normalized = raw MEWS.
  - PARTIAL score: normalized = `raw_score * (11 / 9)`.
  - INCOMPLETE: member is removed with `zrem`.
- Highest risk is read with `zrevrange` (dashboards) or `zscore` for one patient.
- `risk_manager.py` contains the same ranking idea but is not called by the main pipeline; `mews.py` writes the zset directly.

---

## 5. CASSANDRA MODULE

### 5.1 Full CQL schema

`cassandra/schema.cql`:

```cql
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
```

| Schema item | Value |
|---|---|
| Keyspace | `healthtwin` |
| Replication | `SimpleStrategy`, replication factor `1` |
| Table | `vitals_by_stay` |
| Partition key | `patient_id` (ICU stay ID, `int`) |
| Clustering key | `offset_min` (minutes, `int`), descending order |
| Timestamp column | `ts timestamp` (simulated, 2026-01-01 + offset) |
| Vital columns | `hr int`, `rr int`, `spo2 int`, `temp double`, `sbp int` |
| Quality columns | `temp_converted boolean`, `invalid_fields text` |
| Other tables | none |
| Indexes | none |

### 5.2 Every CQL statement used

Prepared statements are created in `VitalsStore.__init__`.

| File:line | CQL | Plain-language purpose / when used |
|---|---|---|
| `cassandra/cassandra_module.py:131-134` | `INSERT INTO vitals_by_stay (patient_id, offset_min, ts, hr, rr, spo2, temp, sbp, temp_converted, invalid_fields) VALUES (?,?,?,?,?,?,?,?,?,?)` | Prepared insert used by `insert_measurement`, `insert_row`, and `insert_many`. Cassandra treats an insert with an existing primary key as an upsert/overwrite. |
| `cassandra/cassandra_module.py:135-138` | `SELECT * FROM vitals_by_stay WHERE patient_id = ? AND offset_min >= ? AND offset_min <= ?` | Prepared range query. Used by `get_range` and `get_all` to read a time window for one stay. |
| `cassandra/cassandra_module.py:139-141` | `SELECT * FROM vitals_by_stay WHERE patient_id = ? LIMIT ?` | Prepared latest query. Because clustering is `offset_min DESC`, returns the newest rows first. Used by `get_latest` and the module demo. |
| `cassandra/cassandra_module.py:142-144` | `SELECT COUNT(*) AS n FROM vitals_by_stay WHERE patient_id = ?` | Prepared count for one partition. Used by `count` to verify loads and idempotence. |
| `cassandra/cassandra_module.py:205` | `SELECT DISTINCT patient_id FROM vitals_by_stay` | Full scan for distinct stays. Used by `list_stays`; the code itself warns "use sparingly". |
| `cassandra/cassandra_module.py:207` | `... LIMIT N` appended to the DISTINCT query | Optional limit for `list_stays`. |

There is **no UPDATE statement** and no DELETE statement. Updates happen implicitly through INSERT upserts.

Execution sites:

- `cassandra/cassandra_module.py:151` — `session.execute` inside `_execute_with_retry`.
- `cassandra/cassandra_module.py:162-164` — `insert_measurement` calls `_execute_with_retry(self._insert, ...)`.
- `cassandra/cassandra_module.py:169` — `insert_row` calls the insert.
- `cassandra/cassandra_module.py:176-178` — `insert_many` uses `execute_concurrent_with_args` on the same prepared insert.
- `cassandra/cassandra_module.py:188-189` — `get_latest` executes the latest select.
- `cassandra/cassandra_module.py:193-194` — `get_range` executes the range select.
- `cassandra/cassandra_module.py:201` — `count` executes the count select.
- `cassandra/cassandra_module.py:208` — `list_stays` executes the DISTINCT select.

### 5.3 Public Python functions in the Cassandra module

| Function | Parameters | Returns | Callers |
|---|---|---|---|
| `event_time_from_offset(offset_min)` | minutes | naive `datetime` = 2026-01-01 + offset | `_params` line 98 |
| `clean_measurement(vitals)` | dict with `hr`, `rr`, `spo2`, `temp`, `sbp` | `(cleaned_dict, invalid_fields_string, temp_converted_bool)` | `insert_measurement` line 161 |
| `DockerAddressTranslator.translate(addr)` | address | translated address (`172.20.0.2` -> `127.0.0.1`) | driver internally |
| `VitalsStore.__init__(hosts=("127.0.0.1",), port=9042, keyspace="healthtwin", retries=3)` | connection options | store object | all scripts |
| `VitalsStore.insert_measurement(patient_id, offset_min, **vitals)` | ID, offset, vitals | `invalid_fields` string | no caller in current pipeline (documented in README) |
| `VitalsStore.insert_row(row)` | already-clean row dict | `None` | `test_idempotence.py` lines 22, 35, 38 |
| `VitalsStore.insert_many(rows, concurrency=8)` | list of row dicts, concurrency | number of rows still failing after retries | `load_clean.py` line 41 |
| `VitalsStore.get_latest(patient_id, limit=20)` | ID, limit | list of row dicts, newest first | `demo_queries.py` line 28, module `__main__` line 225 |
| `VitalsStore.get_range(patient_id, start_offset, end_offset)` | ID, start, end | list of row dicts | `demo_queries.py` line 32, `test_idempotence.py` lines 37/39, `export_data.py` lines 58/69 |
| `VitalsStore.get_all(patient_id)` | ID | all rows for the stay | `graph_demo.py` lines 22/27, `test_idempotence.py` line 16 |
| `VitalsStore.count(patient_id)` | ID | row count for the stay | `load_clean.py` line 45, `demo_queries.py` line 25, `test_idempotence.py` lines 17/23/36/41, module `__main__` line 224 |
| `VitalsStore.list_stays(limit=None)` | optional limit | list of patient IDs | `demo_queries.py` line 24, `graph_demo.py` line 21, `export_data.py` line 46, `test_idempotence.py` line 15, module `__main__` line 223 |
| `VitalsStore.close()` | none | `None` | `__exit__` |
| `VitalsStore.__enter__()` | none | self | `with VitalsStore()` |
| `VitalsStore.__exit__(*exc)` | exception info | `None` | end of `with` block |

### 5.4 How duplicate writes are handled

- The primary key is `((patient_id), offset_min)`. Inserting the same `(patient_id, offset_min)` again is an **overwrite**, not a duplicate row.
- `load_clean.py` is explicitly re-runnable; it loads the same CSV and Cassandra overwrites existing rows.
- `test_idempotence.py` proves this: re-inserting all rows of a stay leaves the count unchanged; re-inserting one key with a different `hr` updates the value and keeps one row, then restores the original.
- `insert_many` retries failed writes up to `self.retries` (default 3) with concurrency 8; it returns the number of rows still failing.
- Missing numeric values are sent as `UNSET_VALUE`, not `NULL`, to avoid creating tombstones (comment at `cassandra_module.py:60`).
- Values are validated and cleaned again by `clean_measurement`: values outside `LIMITS` are dropped and recorded in `invalid_fields`; Fahrenheit temperatures in `(45, 115]` are converted to Celsius.
- Note: `hr`, `rr`, `spo2`, and `sbp` are cast with `int(v)` (line 90), so decimal values are truncated in Cassandra. Redis stores the original string value (for example `"74.5"`), which can make the two stores disagree.

---

## 6. PIPELINE / MEWS

### 6.1 End-to-end flow

The Redis pipeline starts in `Redis/main.py`. `replay.py` reads the **raw** CSVs, not the clean Cassandra files, unless different paths are passed.

```text
main.py:53   check_connection()
main.py:73   load_patients("data/patient_clean.csv")
main.py:76   replay("data/vitalPeriodic.csv", "data/vitalAperiodic.csv", speed, max_events)
  replay.py:89   check_connection()
  replay.py:92   load_events(...)
  replay.py:105  for each event row
    replay.py:126  update_patient_vitals(patient_id, values, offset)
    replay.py:133  validate_measurements(patient_id)
    replay.py:136  calculate_adapted_mews(patient_id)
    replay.py:139  skip if score_usable != "true"
    replay.py:149  alert only for MEDIUM / HIGH / CRITICAL
    replay.py:162  r.sismember("replay_alert_dedup", fingerprint)
    replay.py:166  r.hgetall("patient:{id}")
    replay.py:171  build_event(...)
    replay.py:174  alert_reason(...)
    replay.py:176  create_alert(...)
    replay.py:185  build_alert_doc(...)
    replay.py:187  TODO MongoDB: insert_alert(alert_doc)
    replay.py:190  r.sadd("replay_alert_dedup", fingerprint)
  replay.py:197  print replay summary
main.py:84   show_top_risk()
main.py:86   show_alerts()
```

Step by step:

1. **Read source measurements.**
   `replay.load_events` (`Redis/replay.py:33-84`) uses pandas to read:
   - periodic columns: `patientunitstayid`, `observationoffset`, `temperature`, `sao2`, `heartrate`, `respiration`, `systemicsystolic`
   - aperiodic columns: `patientunitstayid`, `observationoffset`, `noninvasivesystolic`
   It renames them to `patient_id`, `offset`, `temperature`, `spo2`, `heart_rate`, `respiratory_rate`, `invasive_systolic_bp`, `noninvasive_systolic_bp`; concatenates; sorts; groups by `(patient_id, offset)` keeping the last value; and sets `systolic_bp = invasive_systolic_bp.combine_first(noninvasive_systolic_bp)`.
   During this audit, `load_events` produced **1,847,972 events for 2,380 stays**, offset range **-2,845 to 66,473**.

2. **Update the patient's latest values in Redis.**
   `patient_manager.update_patient_vitals` (`Redis/patient_manager.py:47-71`):
   - skips `None` and NaN values,
   - converts every remaining value to a string,
   - writes them plus `last_update_offset` with `HSET`,
   - returns the full patient hash with `HGETALL`.

3. **Validate data quality.**
   `data_quality.validate_measurements` (`Redis/data_quality.py:17-79`):
   - reads the patient hash,
   - checks `heart_rate`, `respiratory_rate`, `spo2`, `temperature`, `systolic_bp` against `LIMITS`,
   - writes `data_completeness_pct`, `data_validity_pct`, `valid_count`, `missing_fields`, `invalid_fields`, `confidence`, `quality`.
   The exact limits are:
   - heart rate `(20, 250)`
   - respiratory rate `(4, 80)`
   - SpO2 `(50, 100)`
   - temperature `(30, 45)`
   - systolic BP `(40, 300)`
   Confidence is `max(0, 1.0 - 0.2 * (missing + invalid))`.
   Quality is `invalid` if any value is invalid, else `partial` if anything is missing, else `ok`.

4. **Compute MEWS and risk.**
   `mews.calculate_adapted_mews` (`Redis/mews.py:6-160`) reads the patient hash, scores four parameters, classifies the result, writes score fields, and updates `patient_risk`. Details are in 6.2.

5. **Skip unusable scores.**
   If `result["score_usable"] != "true"` (`replay.py:139`), the replay removes the patient from the in-memory alert state and continues. `calculate_adapted_mews` already removed the patient from the Redis `patient_risk` zset.

6. **Create alerts only for MEDIUM/HIGH/CRITICAL.**
   `replay.py:149` filters on `level in ("MEDIUM", "HIGH", "CRITICAL")`. It also suppresses repeated alerts for an unchanged `(level, score_type)` during the current replay session (`previous_alert_state`).
   A permanent Redis fingerprint is built as:
   ```text
   {patient_id}|{offset}|{level}|{score_type}|{adapted_mews_score}
   ```
   If the fingerprint is already in `replay_alert_dedup`, the alert is skipped.

7. **Write the Redis alert.**
   `alerts.create_alert` (`Redis/alerts.py:44-74`):
   - `INCR alert_counter` produces the alert ID,
   - `HSET alert:{id}` stores `alert_id`, `patient_id`, `mews`, `severity`, `reason`, `score_type`, `acknowledged=false`,
   - `SADD active_alerts` adds the ID,
   - PARTIAL alerts append `" (PARTIAL score: temperature missing)"` to the text reason.

8. **Build the common event and MongoDB document.**
   `event.build_event` (`Redis/event.py:52-74`) creates the exact dict described in section 8.
   `alerts.build_alert_doc` (`Redis/alerts.py:77-99`) converts that event into a MongoDB-ready dict.
   `Redis/replay.py:187` is the exact TODO point for the MongoDB insert.

9. **Cassandra writes in the current pipeline.**
   **There are none.** The Redis replay never imports `cassandra_module` and never calls `VitalsStore`. Cassandra is filled separately by `cassandra/load_clean.py` from `data/clean/vitals_clean.csv`. Therefore the Cassandra history covers 177 clean stays/48 hours, while the Redis replay covers the raw 2,380 stays with negative offsets up to 66,473 minutes. This is a major integration gap.

10. **MongoDB writes in the current pipeline.**
    **There are none.** There is no MongoDB client, connection, database, collection, insert function, or ack update. The only related code is `build_alert_doc()` and the TODO comment.

### 6.2 How MEWS and risk level are computed

`Redis/mews.py` scores four parameters. All scores are integers.

| Parameter | Valid limits | Score rules |
|---|---|---|
| `heart_rate` | 20-250 | `<=40`: 2; `<=50`: 1; `<=100`: 0; `<=110`: 1; `<=129`: 2; `>129`: 3 |
| `respiratory_rate` | 4-80 | `<=8`: 2; `<=14`: 0; `<=20`: 1; `<=29`: 2; `>29`: 3 |
| `systolic_bp` | 40-300 | `<=70`: 3; `<=80`: 2; `<=100`: 1; `<200`: 0; `>=200`: 2 |
| `temperature` | 30-45 | `<35`: 2; `<38.5`: 0; `>=38.5`: 2 |

Score type rules:

- If any provided field is invalid, **or** any of `heart_rate`, `respiratory_rate`, `systolic_bp` is missing -> `score_type = "INCOMPLETE"`, `risk_level = "INCOMPLETE"`, normalized score is `None`, score is not usable.
- Else if temperature is present -> `score_type = "FULL"`, normalized score = raw score.
- Else (temperature missing but the three base measurements are valid) -> `score_type = "PARTIAL"`, normalized score = `raw_score * (11 / 9)`.

Risk-level thresholds (same for FULL raw score and PARTIAL normalized score):

| Score | Exact `risk_level` string |
|---:|---|
| `0` | `NORMAL` |
| `1` to `2` | `LOW` |
| `3` to `4` | `MEDIUM` |
| `5` to `6` | `HIGH` |
| `> 6` | `CRITICAL` |
| missing/invalid base | `INCOMPLETE` |

The labels are uppercase exact strings. There is no title-case `Low`/`Medium`/`High`.

The exact dict returned by `calculate_adapted_mews` and written to Redis (`mews.py:136-149`):

```python
{
    "adapted_mews_score": str(raw_score) if usable else "",
    "normalized_risk_score": str(round(normalized_score, 2)) if usable else "",
    "risk_level": risk_level,
    "score_type": score_type,
    "score_usable": str(usable).lower(),          # "true" or "false"
    "score_complete": str(score_type == "FULL").lower(),
    "score_missing_fields": ",".join(missing),
    "score_invalid_fields": ",".join(invalid),
    "score_inputs_count": len(values),
    "score_method": "adapted_4_parameter_project_score",
}
```

Example for `hr=112`, `rr=24`, `sbp=98`, `temp=38.6`:

```python
{
    "adapted_mews_score": "7",
    "normalized_risk_score": "7.0",
    "risk_level": "CRITICAL",
    "score_type": "FULL",
    "score_usable": "true",
    "score_complete": "true",
    "score_missing_fields": "",
    "score_invalid_fields": "",
    "score_inputs_count": "4",   # actually an int before Redis string conversion
    "score_method": "adapted_4_parameter_project_score",
}
```

Note: `event.py`'s docstring example uses these same vitals but claims `mews: 6` and `level: "HIGH"`. The implemented scoring actually gives `7` and `"CRITICAL"`. The docstring is stale.

### 6.3 Alert reasons

`alerts.alert_reason` (`Redis/alerts.py:6-41`) checks the patient hash and appends:

- `"High temperature"` if `temperature >= 38.5`
- `"High heart rate"` if `heart_rate > 100`
- `"Rapid respiration"` if `respiratory_rate > 20`
- `"Low oxygen saturation"` if `spo2 < 92`
- `"Low systolic blood pressure"` if `systolic_bp < 100`

If no rule matches, it returns `["Elevated MEWS score"]`. The result is a list, because MongoDB will store an array.

### 6.4 Existing MongoDB code

| Item | Status |
|---|---|
| MongoDB driver import (`pymongo`, `motor`, etc.) | **NOT FOUND** |
| MongoDB connection/URI | **NOT FOUND** |
| Database name | **NOT FOUND** |
| Collections (for example alerts, nurse_actions) | **NOT FOUND** |
| Insert/update/query functions | **NOT FOUND** |
| MongoDB ack update | **NOT FOUND** |
| Date/time handling | only `datetime.fromisoformat(event["ts"])` in `build_alert_doc` |
| Existing MongoDB-ready code | `alerts.build_alert_doc()` at `Redis/alerts.py:77-99`; TODO at `Redis/replay.py:187`; comments/docstrings in `event.py` and `alerts.py` |

---

## 7. DASHBOARD

| File | Framework | Reads from Redis | Reads from Cassandra | Reads from MongoDB |
|---|---|---|---|---|
| `Redis/app.py` | Streamlit | `fetch_ranking` -> `ZREVRANGE patient_risk` + pipeline `HGETALL patient:{id}`; `get_active_alerts` -> `SMEMBERS`/`HGETALL`; `get_patient` -> `HGETALL`; `acknowledge_alert` -> `EXISTS`/`HSET`/`SREM`; reset -> `SCAN`/`DELETE` | no | no |
| `Redis/dashboard_app.py` | Streamlit | `get_patients` -> `SCAN patient:*` + `HGETALL` + `ZSCORE`; `get_alerts` -> active alerts; patient lookup -> `HGETALL`/`ZSCORE`; `acknowledge_alert` | no | no |
| `Redis/dashboard_queries.py` | Plain Python CLI | `show_top_risk` -> `ZREVRANGE` + `HGETALL`; `show_alerts` -> active alerts; `show_patient` -> `HGETALL` | no | no |
| `cassandra/graph_demo.py` | matplotlib (not Streamlit) | no | `VitalsStore.get_all` / `list_stays` | no |
| `cassandra/demo_queries.py` | Plain Python CLI | no | `VitalsStore.get_latest` / `get_range` / `count` | no |

There is **no dashboard page or function that displays MongoDB alerts/nurse actions**. The active-alert UI is entirely Redis-backed. `acknowledge_alert` updates only Redis; it does not touch `acked_by`/`acked_at` fields in `build_alert_doc`, which remain `None`.

---

## 8. INTEGRATION CONTRACT FOR MONGODB

### 8.1 Exact Python dict produced per measurement/analysis

`event.build_event` (`Redis/event.py:52-74`) produces this dict for each measurement that is eligible for an alert. Actual output for `hr=112, rr=24, spo2=93, sbp=98, temp=38.6`:

```python
{
    "patient_id": 141168,              # int; ICU stay ID (patientunitstayid)
    "ts": "2026-01-01T01:35:00",       # str; SIM_START + offset, naive ISO, no timezone
    "offset": 95,                      # int; minutes since ICU admission
    "hr": 112.0,                       # float or None
    "rr": 24.0,                        # float or None
    "spo2": 93.0,                      # float or None
    "sbp": 98.0,                       # float or None
    "temp": 38.6,                      # float or None
    "mews": 7.0,                       # float or None; raw adapted MEWS
    "normalized": 7.0,                 # float or None; ranking score
    "level": "CRITICAL",               # str; NORMAL/LOW/MEDIUM/HIGH/CRITICAL/INCOMPLETE/UNKNOWN
    "score_type": "FULL",              # str; FULL/PARTIAL/INCOMPLETE/UNKNOWN
    "quality": "ok",                   # str; ok/partial/invalid/unknown
    "confidence": 1.0                  # float or None; 0..1
}
```

There is no `patientunitstayid` key in the event; `patient_id` is the ICU stay ID.

`alerts.build_alert_doc(alert_id, event, reasons)` returns the MongoDB-ready document:

```python
{
    "alert_id": 42,                    # int; int(alert_id) from Redis
    "patient_id": 141168,              # int; ICU stay ID
    "ts": datetime(2026, 1, 1, 1, 35), # datetime; naive, from datetime.fromisoformat(event["ts"])
    "level": "CRITICAL",               # str
    "mews": 7.0,                       # float
    "score_type": "FULL",              # str
    "reasons": [
        "High temperature",
        "High heart rate",
        "Rapid respiration",
        "Low systolic blood pressure"
    ],                                 # list[str]
    "vitals_snapshot": {
        "hr": 112.0,
        "rr": 24.0,
        "spo2": 93.0,
        "sbp": 98.0,
        "temp": 38.6,
        "confidence": 1.0,
        "quality": "ok"
    },                                 # dict[str, float|None|str]
    "status": "open",                  # str
    "acked_by": None,                  # None
    "acked_at": None                   # None
}
```

### 8.2 Exact insertion point in the code

The MongoDB call belongs at **`Redis/replay.py:187`**, inside `replay()`, in the `else` branch that handles a new alert. The surrounding code is:

```python
166:                    patient_data = r.hgetall(
167:                        f"patient:{patient_id}"
168:                    )
169:
170:                    # Common event: same format for all databases.
171:                    event = build_event(patient_id, offset, patient_data)
172:
173:                    # List of reasons (array in MongoDB).
174:                    reasons = alert_reason(patient_data)
175:
176:                    alert_id = create_alert(
177:                        patient_id,
178:                        result["adapted_mews_score"],
179:                        level,
180:                        reasons,
181:                        score_type
182:                    )
183:
184:                    # Document ready for MongoDB (same alert_id as Redis).
185:                    alert_doc = build_alert_doc(alert_id, event, reasons)
186:
187:                    # TODO MongoDB: insert_alert(alert_doc)
188:
189:                    # Remember this event permanently in Redis.
190:                    r.sadd(ALERT_DEDUP_KEY, fingerprint)
```

Variables available at line 187:

| Variable | Type | Meaning |
|---|---|---|
| `alert_doc` | `dict` | Complete MongoDB-ready document shown above |
| `alert_id` | `str` | Redis alert ID; `alert_doc["alert_id"]` is the `int` version |
| `event` | `dict` | Common event (section 8.1) |
| `reasons` | `list[str]` | Alert reasons |
| `patient_id` | `str` | Patient/ICU stay ID as a string |
| `offset` | `int` | Minutes since ICU admission |
| `level` | `str` | `MEDIUM`/`HIGH`/`CRITICAL` |
| `score_type` | `str` | `FULL`/`PARTIAL` |
| `result` | `dict` | Full MEWS result from `calculate_adapted_mews` |
| `patient_data` | `dict` | Redis patient hash (latest vitals + demographics) |
| `fingerprint` | `str` | Dedup fingerprint: `patient_id|offset|level|score_type|mews` |
| `r` | Redis client | Global Redis client |

Practical integration note: Redis alert creation happens before line 187. If the Mongo insert fails and the exception is not caught, the Redis alert and dedup write may still happen (dedup is after the TODO), so partial failure handling must be designed. Also, `acknowledge_alert()` currently updates only Redis; to satisfy `acked_by`/`acked_at` in Mongo, the ack path must be extended in the same change.

### 8.3 Shared constants that MongoDB must reuse

| Constant/convention | Exact value/rule | Source |
|---|---|---|
| ICU stay ID | `patient_id = patientunitstayid`, integer; **not** `uniquepid` | `event.py:8`, `event.py:59`, `schema.cql:8` |
| Redis alert ID | string from `INCR alert_counter`; Mongo `alert_id` must be `int(alert_id)` | `alerts.py:52`, `alerts.py:84` |
| Simulated time anchor | `SIM_START = datetime(2026, 1, 1, 0, 0, 0)` | `event.py:26` |
| Event timestamp format | `YYYY-MM-DDTHH:MM:SS`, naive, no timezone suffix | `event.py:47-49` |
| Mongo document timestamp | `datetime.fromisoformat(event["ts"])`, naive | `alerts.py:86` |
| Offset name | Event uses `offset`; Cassandra uses `offset_min`; both mean minutes since ICU admission | `event.py:61`, `schema.cql:9` |
| Risk labels | `NORMAL`, `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`, `INCOMPLETE` (uppercase exact strings); event fallback `UNKNOWN` | `mews.py:96-132`, `event.py:69` |
| Score types | `FULL`, `PARTIAL`, `INCOMPLETE`; event fallback `UNKNOWN` | `mews.py:96-116`, `event.py:70` |
| Quality labels | `ok`, `partial`, `invalid`; event fallback `unknown` | `data_quality.py:60-65`, `event.py:71` |
| Alert status | `"open"` initially; `acked_by`/`acked_at` are `None` | `alerts.py:96-98` |
| Reasons | MongoDB array of strings; default `["Elevated MEWS score"]` | `alerts.py:41`, `alerts.py:90` |
| MEWS value | `event["mews"]` is the raw adapted MEWS float; `event["normalized"]` is the ranking score | `event.py:67-68` |
| Ranking score | Redis `patient_risk` score is normalized: FULL = raw, PARTIAL = raw * 11/9 | `mews.py:100-121`, `mews.py:153-156` |
| Collection names | **NOT FOUND**; no existing Mongo collection exists. The new owner must choose and document them. | no code |

---

## 9. TESTS AND CURRENT STATE

### 9.1 Existing tests/scripts

| Test/script | What it does | How to run | Safety |
|---|---|---|---|
| `Redis/test_mews.py` | Writes `TEST001`, runs `validate_measurements` + `calculate_adapted_mews`, prints the hash, deletes the test patient and removes it from the ranking | `py -3 Redis\test_mews.py` from project root, with Redis running | **Writes to Redis**; not read-only |
| `Redis/test_redis.py` | `SET patient:123 "Healthy"` then `GET`; leaves the key behind | `py -3 Redis\test_redis.py` | **Writes to Redis**; leaves a string-valued `patient:*` key that can break `dashboard_app.get_patients()` |
| `cassandra/test_idempotence.py` | Re-inserts a stay's rows, checks count unchanged, changes one `hr`, checks overwrite, restores original | `py -3 cassandra\test_idempotence.py` (optional patient ID), with Cassandra running and `cassandra-driver` installed | **Writes to Cassandra** (then restores) |
| `cassandra/load_clean.py` | Re-runnable full load; verifies stored count equals file count | `py -3 cassandra\load_clean.py data\clean\vitals_clean.csv` | **Writes to Cassandra** |
| `cassandra/demo_queries.py` | Read-only latest/range demo | `py -3 cassandra\demo_queries.py [patient_id]` | Read-only |
| `cassandra/export_data.py` | Read-only export (writes a CSV output file) | `py -3 cassandra\export_data.py --out vitals_raw.csv` | Writes an output CSV, not a DB |
| `cassandra/graph_demo.py` | Read-only DB read; writes a PNG | `py -3 cassandra\graph_demo.py [patient_id]` | Writes a PNG |
| `Redis/main.py` | End-to-end replay | `py -3 Redis\main.py --max-events 1000 --speed 0` | Writes Redis |
| `Redis/app.py` / `dashboard_app.py` | Streamlit dashboards (can run replay/reset) | `py -3 -m streamlit run Redis\app.py` | Read-only until buttons are pressed |

There is no pytest/unittest suite, no `pytest.ini`, and no CI configuration.

### 9.2 Read-only smoke tests actually performed

| Check | Result |
|---|---|
| Port check for Redis 6379 / Cassandra 9042 / MongoDB 27017 | All three: `CLOSED TimeoutError` |
| `docker ps` | Docker daemon not running: `failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine; ... The system cannot find the file specified.` |
| Import Redis modules `alerts, data_quality, patient_manager, redis_connection, vital_loader, risk_manager, dashboard_queries, replay` | `all Redis modules import OK` |
| `py -3 Redis\main.py --max-events 1` | No output; still running after 30 s, terminated by the tool. Redis was unreachable and the client has no connect timeout. |
| `py -3 Redis\replay.py --max-events 1` | Same: no output; terminated after 30 s. |
| Import `cassandra_module` | Fails: `ModuleNotFoundError: No module named 'cassandra.cluster'` (the `cassandra-driver` package is not installed) |
| Event smoke test (`build_event` + `event_to_json`) | Works. Output: `{"patient_id": 141168, "ts": "2026-01-01T01:35:00", "offset": 95, "hr": 112.0, "rr": 24.0, "spo2": 93.0, "sbp": 98.0, "temp": 38.6, "mews": 6.0, "normalized": 6.0, "level": "HIGH", "score_type": "FULL", "quality": "ok", "confidence": 1.0}` (this uses the fake hash from `event.__main__`, not a real score) |
| MEWS logic with an in-memory fake Redis | Works. See results below. |
| `load_events` on the real raw CSVs | Works: 1,847,972 events, 2,380 stays, offsets -2,845 to 66,473 |
| `vitals_clean.csv` SHA-256 | Matches `CHECKSUM.txt` |
| `selected_stays.csv` vs `vitals_clean.csv` | 177 selected stays, 177 present in clean data, no missing stays |

MEWS fake-Redis results:

```text
FULL_HIGH     hr=112 rr=24 sbp=98 temp=38.6 -> score 7, normalized 7.0, CRITICAL, FULL, usable true
FULL_NORMAL   hr=80  rr=14 sbp=120 temp=37.0 -> score 0, normalized 0.0, NORMAL, FULL, usable true
PARTIAL       hr=80  rr=14 sbp=120, no temp -> score 0, normalized 0.0, NORMAL, PARTIAL, usable true
INCOMPLETE    hr=80  rr=14, no sbp/temp     -> score "", normalized "", INCOMPLETE, usable false
INVALID       hr=999 rr=14 sbp=120 temp=37 -> score "", normalized "", INCOMPLETE, usable false
missing patient                            -> {"error": "Patient not found"}
```

The destructive integration tests (`test_mews.py`, `test_redis.py`, `test_idempotence.py`) were **not executed**, because no services are running and they write to Redis/Cassandra. The instructions for this audit allowed only read-only commands.

### 9.3 Bugs, TODOs, missing pieces, and inconsistencies

| # | Issue | Evidence |
|---:|---|---|
| 1 | No `docker-compose` file exists, although `cassandra/README.md` tells users to run `docker compose up -d`. | Repository tree; README line 8. |
| 2 | Root entry points and root `requirements.txt` are deleted in the working tree; current code lives only in `Redis/` and `cassandra/`, both untracked. | `git status` shows 16 deleted root files and `?? Redis/`, `?? cassandra/`. |
| 3 | Cassandra is not called by the Redis pipeline at all. `event.py` claims the same event is sent to Cassandra, but only Redis writes happen in `replay.py`. | `replay.py` imports no Cassandra module; Cassandra is loaded separately by `load_clean.py`. |
| 4 | MongoDB is not implemented at all. Only a document builder and a TODO exist. | `Redis/replay.py:187`; no Mongo driver/URI/collection anywhere. |
| 5 | Redis `main.py --reset` does not delete `replay_alert_dedup`, while `app.py` Reset does. A CLI reset can therefore leave old dedup fingerprints and cause the next replay to skip alerts. | `main.py:64-68` vs `app.py:125`. |
| 6 | Patient ID type is inconsistent: string in Redis keys/hash/ranking, int in event/Cassandra/alert document, and `uniquepid` is a completely different string ID not used by the pipeline. | `patient_manager.py:8`, `event.py:59`, `schema.cql:8`, `alerts.py:62`. |
| 7 | Timestamp formats differ: Redis `last_update_offset` is a string of minutes; event `ts` is a naive ISO string; Cassandra and Mongo use naive `datetime`; no timezone is ever attached. | `patient_manager.py:67`, `event.py:49`, `alerts.py:86`, `cassandra_module.py:35`. |
| 8 | Redis replay uses the **raw** CSVs by default (1,847,972 events, 2,380 stays, negative offsets, up to 66,473 minutes), while Cassandra uses the **clean** 177-stay/48-hour dataset. The two stores do not describe the same population or time window. | `main.py:29-39`; `replay.load_events`; `load_clean.py`; raw vs clean row counts. |
| 9 | Validation limits disagree between modules: Redis `data_quality`/`mews` allow RR up to 80 and temperature only 30-45; Cassandra uses RR 4-70 and temperature 25-45. The cleaning notebooks also use RR 4-70 and temp 25-45. | `data_quality.py:5-11`, `mews.py:14-49`, `cassandra_module.py:38-44`; notebooks. |
| 10 | Cassandra casts `hr`, `rr`, `spo2`, `sbp` to `int`, truncating decimals; Redis stores the original string. Values can differ across stores. | `cassandra_module.py:90`, `patient_manager.py:64`. |
| 11 | `cassandra-driver` is not installed, so all Cassandra scripts fail immediately at import. The declared requirements are unpinned. | Smoke test: `ModuleNotFoundError: No module named 'cassandra.cluster'`. |
| 12 | Redis client has no `socket_connect_timeout` / `socket_timeout`; when Redis is unreachable, `main.py` and `replay.py` hang instead of failing. `check_connection` catches only `ConnectionError`, not `TimeoutError`. | `redis_connection.py:4-18`; 30-second no-output runs. |
| 13 | `test_redis.py` writes a **string** `patient:123`; `dashboard_app.get_patients()` scans `patient:*` and calls `hgetall` on every key, which would raise a WRONGTYPE error for that key. | `test_redis.py:9`; `dashboard_app.py:48-50`. |
| 14 | `vital_loader.py` is unused by `main.py`; `risk_manager.py` is unused by the pipeline. They duplicate functionality and can confuse a new team member. | `main.py` imports `patient_manager.load_patients`, not `vital_loader`; `mews.py` writes the zset directly. |
| 15 | Two different Streamlit dashboards exist (`app.py` and `dashboard_app.py`); there is no README saying which is canonical. | Both files are entry points. |
| 16 | `event.py` docstring example is wrong: it says the same vitals produce MEWS 6 / HIGH, but the implemented score produces 7 / CRITICAL. | Compare `event.py:6-18` with actual MEWS result. |
| 17 | `acknowledge_alert` updates only Redis; Mongo document fields `acked_by` and `acked_at` have no writer. | `alerts.py:118-132`, `alerts.py:97-98`. |
| 18 | No MongoDB collection/index/unique-key design exists. `alert_id` is the only natural shared key between Redis and the future Mongo document, but duplicate protection is not implemented in Mongo. | No Mongo code; `build_alert_doc` only. |
| 19 | `dashboard_app.get_alerts()` overwrites the alert hash's `score_type` based on the reason text rather than reading the stored `score_type` field. This only works because `create_alert` adds a PARTIAL marker to the text. | `dashboard_app.py:60-66`. |
| 20 | `list_stays()` uses `SELECT DISTINCT patient_id` on a full table; the code itself warns it is expensive. | `cassandra_module.py:203-208`. |
| 21 | Cassandra `DockerAddressTranslator` hard-codes one Docker IP `172.20.0.2` -> `127.0.0.1`; a different Docker network/container IP breaks it. | `cassandra_module.py:110-114`. |
| 22 | `cassandra/README.md` says Python 3.10/3.11, but the current environment is Python 3.13.2; compatibility was not verified. | README line 10; `py -3 --version`. |
| 23 | No tests for `alerts.py`, `event.py`, `patient_manager.py`, `data_quality.py`, `replay.py`, or the dashboards; only manual scripts. | Test file inventory. |
| 24 | The Redis dashboard's reset/rescan pattern and the CLI reset are duplicated with different key lists; future keys can easily be forgotten. | `main.py:56-70`, `app.py:121-126`. |

---

## 10. GLOSSARY

| Term | Plain-language explanation |
|---|---|
| **eICU** | A public critical-care database. HealthTwin uses CSV extracts with one row per measurement and an offset in minutes since ICU admission. |
| **ICU stay / `patientunitstayid`** | One admission to an intensive-care unit. It is the `patient_id` used by this project. One real patient (`uniquepid`) can have several ICU stays. |
| **Offset (`observationoffset`, `offset_min`, `offset`)** | Minutes since ICU admission. Negative values mean the measurement happened before ICU admission. |
| **Simulated timestamp (`ts`)** | eICU gives offsets, not real dates. HealthTwin invents a fixed start `2026-01-01 00:00:00` and adds the offset to get a timestamp. |
| **Naive datetime** | A Python `datetime` with no timezone attached. `2026-01-01 01:35:00` is naive; `2026-01-01T01:35:00+00:00` is timezone-aware. This project uses naive values. |
| **Redis** | An in-memory key-value store. HealthTwin uses it for the "live" current state: latest vitals, scores, ranking, and alerts. |
| **Redis hash** | A Redis value that maps field names to values, like a small dictionary. Example: `patient:141168` contains `heart_rate`, `temperature`, etc. |
| **Redis set** | An unordered collection of unique strings. Used here for `active_alerts` and `replay_alert_dedup`. |
| **Redis sorted set (zset)** | A collection of unique members, each with a numeric score, kept sorted by score. Used here for `patient_risk`: member = patient ID, score = normalized risk. |
| **`ZADD` / `ZREM` / `ZREVRANGE` / `ZSCORE`** | Sorted-set commands: add/update a member with a score, remove a member, read members from highest to lowest score, read one member's score. |
| **`HSET` / `HGETALL`** | Hash commands: set one or more fields, read the whole hash. |
| **`SADD` / `SREM` / `SMEMBERS` / `SISMEMBER`** | Set commands: add members, remove a member, list members, test membership. |
| **`INCR`** | Atomically increments an integer stored as a string and returns the new value; used to generate alert IDs. |
| **`SCAN` / `SCAN_ITER`** | Iterates over keys matching a pattern without blocking Redis; used for `patient:*` and `alert:*` during reset/dashboard reads. |
| **`EXPIRE` / TTL** | Sets a lifetime for a key. HealthTwin does **not** use TTL, so Redis keys persist until explicitly deleted. |
| **Cassandra** | A distributed wide-column database. HealthTwin uses it as append-only history of vitals, partitioned by ICU stay and ordered by offset. |
| **Keyspace** | Cassandra's top-level namespace, similar to a database. Here: `healthtwin`. |
| **Table** | Cassandra's data container. Here: `vitals_by_stay`. |
| **Partition key** | The column that decides which Cassandra node stores a row and groups rows together. Here: `patient_id`. All rows for one stay are in one partition. |
| **Clustering key** | The column that sorts rows inside a partition. Here: `offset_min`, descending, so the newest measurement comes first. |
| **Primary key** | `((patient_id), offset_min)`: partition key plus clustering key. It uniquely identifies a row. |
| **Upsert** | In Cassandra, `INSERT` with an existing primary key overwrites the row instead of creating a duplicate. |
| **Replication factor** | How many copies of each row Cassandra keeps. Here: `1` (one copy, simple local setup). |
| **Tombstone** | A deletion marker in Cassandra. Writing `NULL` repeatedly can create tombstones; this is why the module uses `UNSET_VALUE` for missing values. |
| **Prepared statement** | A CQL query parsed once and executed many times with different parameters. Found in `VitalsStore.__init__`. |
| **MEWS** | Modified Early Warning Score: a points system based on vital signs. HealthTwin uses an "adapted 4-parameter" score with heart rate, respiratory rate, systolic BP, and temperature. Higher score = higher risk. |
| **FULL / PARTIAL / INCOMPLETE** | Score types. FULL = all four parameters valid; PARTIAL = the three base parameters valid but temperature missing (score rescaled by 11/9); INCOMPLETE = invalid value or missing base parameter, no usable score. |
| **Normalized risk score** | The score stored in the `patient_risk` ranking. For FULL it equals the raw MEWS; for PARTIAL it is scaled to the 0-11 full scale. |
| **Risk level** | Uppercase label: `NORMAL`, `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`, or `INCOMPLETE`. |
| **Data quality / confidence** | `validate_measurements` checks ranges and missing values and computes completeness, validity, a 0-1 confidence, and a quality label (`ok`, `partial`, `invalid`). |
| **Alert** | A Redis hash created when a patient's level is MEDIUM/HIGH/CRITICAL. It contains the patient, MEWS, severity, textual reason, and acknowledgement flag. |
| **Alert fingerprint / dedup** | A string such as `141168|95|CRITICAL|FULL|7` stored in the `replay_alert_dedup` set so the same event does not create a second alert. |
| **MongoDB document** | A JSON-like record. `build_alert_doc` creates the future alert document but nothing writes it yet. |
| **Nurse action** | A planned MongoDB concept for recording nurse responses to alerts. **NOT FOUND** in the code. |
| **Streamlit** | A Python framework for quick data dashboards. `app.py` and `dashboard_app.py` are Streamlit apps. |

---

## Final report location

```text
C:\Users\Utilisateur\Desktop\HealthTwin\HEALTHTWIN_REPORT.md
```
