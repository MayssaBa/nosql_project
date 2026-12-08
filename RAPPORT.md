# Rapport HealthTwin

## 1. Objectif

Suivre l'etat de sante de patients en reanimation a partir des donnees eICU.
Les mesures sont rejouees dans le temps, scorees avec un MEWS adapte, puis
exposees dans un tableau de bord.

## 2. Architecture

- `configuration.py` : parametres, chemins et seuils partages.
- `metier/` : regles metier pures (qualite des donnees, score MEWS, format d'evenement).
- `stockage/` : adaptateurs de stockage (Redis etat courant, Cassandra historique, MongoDB alertes).
- `traitement/` : rejeu des mesures et point d'entree en ligne de commande.
- `tableau_de_bord/` : application Streamlit.

## 3. Stockage

| Base      | Role                         | Contenu principal              |
|-----------|------------------------------|--------------------------------|
| Redis     | Etat courant                 | Hash patient, classement, alertes |
| Cassandra | Historique                   | Mesures par sejour, par offset |
| MongoDB   | Dossiers et actions          | Alertes, acquittements         |

## 4. Flux de traitement

1. Les mesures nettoyees sont lues dans `donnees/propres/vitals_clean.csv`.
2. Chaque mesure met a jour l'etat courant du patient dans Redis.
3. La qualite des donnees et le score MEWS sont calcules.
4. Les alertes sont creees dans Redis et preparees pour MongoDB.
5. Le tableau de bord lit Redis pour afficher le classement et les alertes.

## 5. Donnees

- `donnees/brutes/` : fichiers eICU bruts, non modifies.
- `donnees/propres/` : fichiers nettoyes, noms d'origine conserves.
- `notebooks/` : notebooks de nettoyage et d'analyse, contenu inchange.

## 6. Execution

```bash
docker compose up -d
python -m pip install -r requirements.txt
python -m traitement.rejeu_mesures --reset
python -m streamlit run tableau_de_bord/application.py
python -m pytest
```

## 7. Elements archives

Les fichiers suivants ont ete deplaces dans `_archive/` lors du nettoyage et ne
font plus partie de l'application active :

- `analytics_redis.py` : requetes analytiques reprises dans le stockage Redis.
- `Redis/main.py`, `Redis/dashboard_queries.py` : fusionnes dans le rejeu et le stockage.
- `cassandra/load_clean.py`, `demo_queries.py`, `graph_demo.py` : scripts de demonstration.
- `export_data.py` : agregation par fenetre reprise dans `stockage/cassandra_historique.py`.
- `pretraitement_patient_dataset.ipynb` : brouillon de preparation patient obsolete.
- Anciens rapports et captures d'ecran.

## 8. Etat du refactoring

- Phase 0 : sauvegarde et branche de travail.
- Phase 1 : audit et archivage des fichiers obsoletes.
- Phase 2 : structure francaise, configuration centralisee, fusions de modules.
- Phases suivantes : coherence metier, integration MongoDB, agregations, tableau de bord, tests, rapport final.
