# HealthTwin

Experimental digital-twin prototype for monitoring intensive-care patients
(eICU-CRD data). Current state in Redis, history in Cassandra, records and
alerts in MongoDB, Streamlit dashboard.

> Study prototype, **not a medical device**. Time is **simulated**
> (`2026-01-01` + `offset_min`).

## Prerequisites

- Python 3.13
- Docker Desktop (Redis, Cassandra, MongoDB)

## Install

```bash
docker compose up -d
py -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` if you need to change hosts or paths.

## Run

From the repository root:

```bash
py -m traitement.rejeu_mesures --reset
py -m traitement.rejeu_mesures --speed 0 --max-events 5000
py -m streamlit run tableau_de_bord/application.py
```

## Tests

```bash
py -m pytest
```

## Guide

- `HealthTwin_Guide.pdf` (English) — simple project overview.
- `HealthTwin_Guide_FR.pdf` (français) — guide + glossaire technique + données utilisées.
