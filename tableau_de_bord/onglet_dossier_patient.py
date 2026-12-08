"""Onglet Dossier Patient - affichage des dossiers patients depuis MongoDB."""

import pandas as pd
import streamlit as st

import configuration
from stockage.mongo_dossiers_alertes import MongoStore


def format_allergies(value):
    if not value:
        return None
    if isinstance(value, list):
        names = [str(item) for item in value if str(item).strip()]
        return ", ".join(names) or None
    return str(value) or None


def tab_dossier_patient(mongo):
    if mongo is None:
        st.warning("MongoDB injoignable : onglet Dossier patient indisponible.")
        st.caption(
            "Démarrez MongoDB : `docker start healthtwin-mongo`, puis actualisez."
        )
        return
    try:
        ids = sorted(mongo.patients.distinct("patientunitstayid"))
    except Exception as exc:
        st.warning(f"MongoDB : liste des patients impossible ({exc}).")
        return
    if not ids:
        st.info("Aucun patient dans MongoDB. Lancez le rejeu dans la barre latérale.")
        return
    patientunitstayid = st.selectbox(
        "Patient (patientunitstayid)", ids, key="dossier_patient"
    )
    try:
        patient = mongo.get_patient(patientunitstayid)
        analyses = mongo.get_analyses(patientunitstayid)
    except Exception as exc:
        st.warning(f"MongoDB : lecture du dossier impossible ({exc}).")
        return
    if patient is None:
        st.info("Dossier introuvable pour ce séjour.")
        return

    st.markdown(f"### Dossier patient {patientunitstayid}")
    i1, i2, i3 = st.columns(3)
    i1.metric("Sexe", patient.get("gender") or "Non renseigné")
    i2.metric("Âge", patient.get("age") or "Non renseigné")
    i3.metric("Unité", patient.get("unittype") or "Non renseigné")
    st.write(
        "**Diagnostic d'admission :** "
        f"{patient.get('apacheadmissiondx') or 'Non renseigné'}"
    )
    st.write(
        f"**Allergies :** {format_allergies(patient.get('allergies')) or 'Non renseigné'}"
    )
    st.write(
        f"**Hôpital :** {patient.get('hospitalid') or '—'} · "
        f"**Secteur :** {patient.get('wardid') or '—'}"
    )

    st.subheader("Chronologie des analyses")
    if not analyses:
        st.info("Aucune analyse enregistrée pour ce patient.")
        return
    timeline = []
    for analysis in analyses:
        factors = analysis.get("explanatory_factors") or []
        timeline.append(
            {
                "Fenêtre (min)": analysis.get("window_start"),
                "MEWS": analysis.get("mews_score"),
                "Risque": analysis.get("risk_level"),
                "Type": analysis.get("score_type"),
                "Facteurs explicatifs": ", ".join(map(str, factors)) or "—",
            }
        )
    st.dataframe(pd.DataFrame(timeline), use_container_width=True, hide_index=True)

    st.caption(
        f"Explications des {min(8, len(analyses))} dernières fenêtres "
        f"({len(analyses)} au total) :"
    )
    for analysis in list(reversed(analyses))[:8]:
        label = (
            f"t+{analysis.get('window_start', '?')} min · "
            f"MEWS {analysis.get('mews_score', '—')} · "
            f"{analysis.get('risk_level', '?')}"
        )
        with st.expander(label):
            measurements = analysis.get("measurements") or {}
            st.write(
                "Mesures : "
                + (", ".join(f"{k}={v}" for k, v in measurements.items()) if measurements else "—")
            )
            factors = analysis.get("explanatory_factors") or []
            st.write(
                "Facteurs explicatifs : "
                + (", ".join(map(str, factors)) if factors else "aucun enregistré")
            )
            st.write(f"Qualité : {analysis.get('quality_indicators') or '—'}")
            st.write(f"Règle : {analysis.get('rule_version') or '—'}")