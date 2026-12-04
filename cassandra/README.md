# HealthTwin - Module Cassandra (Personne 2)

Historique des constantes vitales (eICU), une partition par séjour ICU.
Source : le jeu de données nettoyé de l'équipe (`vitals_clean.csv`, issu des
notebooks de prétraitement vitalPeriodic + vitalAperiodic).

## Lancer
1. docker compose up -d   (attendre "Startup complete" dans `docker logs cass`)
2. docker exec -i cass cqlsh < schema.cql
3. pip install -r requirements.txt   (Python 3.10/3.11 64 bits)
4. python load_clean.py vitals_clean.csv   (relançable sans doublons)

## Utiliser
    from cassandra_module import VitalsStore
    with VitalsStore() as store:
        store.insert_measurement(patient_id, offset_min, hr=80, rr=14, spo2=97)
        store.get_latest(patient_id, 10)
        store.get_range(patient_id, start_offset, end_offset)

Format commun : patient_id = séjour ICU (patientunitstayid) ; offset_min en minutes
depuis l'admission ; ts = 2026-01-01 + offset ; hr, rr, spo2, temp (°C), sbp ;
valeur manquante = non écrite (None) ; invalid_fields = valeurs écartées ('' = ok).

## Scripts
load_clean.py, test_idempotence.py, demo_queries.py, graph_demo.py, export_data.py
