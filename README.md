# HealthTwin

Prototype de jumeau numerique pour le suivi des patients en reanimation :
etat courant dans Redis, historique dans Cassandra, alertes et actions dans
MongoDB, tableau de bord Streamlit.

## Prerequis

- Python 3.13
- Docker Desktop (Redis, Cassandra, MongoDB)

## Installation

```bash
docker compose up -d
python -m pip install -r requirements.txt
```

## Commandes

Toutes les commandes s'executent depuis la racine du depot avec `python -m`.

Rejouer les mesures (remplit l'etat courant Redis) :

```bash
python -m traitement.rejeu_mesures --reset
python -m traitement.rejeu_mesures --speed 0 --max-events 5000
```

Tableau de bord :

```bash
python -m streamlit run tableau_de_bord/application.py
```

Tests :

```bash
python -m pytest
```

## Donnees

- `donnees/brutes/` : fichiers eICU bruts (`vitalPeriodic.csv`, `vitalAperiodic.csv`).
- `donnees/propres/` : CSV nettoyes. `vitals_clean.csv` est la source partagee
  unique ; les noms de fichiers sont conserves car les notebooks les produisent.
- `notebooks/` : notebooks de nettoyage et d'analyse (contenu inchange).

## Configuration

Copier `.env.example` vers `.env` et adapter si besoin. Les valeurs par defaut
pointent vers `localhost` et `donnees/propres/`.

## Structure

```text
configuration.py            Parametres et chemins partages
metier/                     Regles metier (qualite, score MEWS, evenement)
stockage/                   Adaptateurs Redis, Cassandra, MongoDB
traitement/                 Rejeu des mesures et CLI
tableau_de_bord/            Application Streamlit
tests/                      Tests
notebooks/                  Nettoyage et analyses
donnees/brutes/             Donnees eICU brutes
donnees/propres/            Donnees nettoyees partagees
```

## Services Docker

| Service   | Image            | Port  |
|-----------|------------------|-------|
| redis     | redis:8.8.5      | 6379  |
| cassandra | cassandra:5.0.9  | 9042  |
| mongo     | mongo:8.0.32     | 27017 |
