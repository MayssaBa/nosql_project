"""Onglet Live - affichage en temps réel depuis Redis."""

from turtle import st

import pandas as pd

import configuration
from stockage.redis_etat_courant import (
    get_active_alerts,
    get_patient,
    r,
    top_risk_patients,
)

LEVEL_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "NORMAL"]
LEVEL_COLORS = {
    "CRITICAL": "#b91c1c",
    "HIGH": "#ea580c",
    "MEDIUM": "#ca8a04",
    "LOW": "#2563eb",
    "NORMAL": "#16a34a",
    "INCOMPLETE": "#6b7280",
}

VITALS = [
    ("heart_rate", "Fréq. cardiaque", "bpm"),
    ("respiratory_rate", "Fréq. resp.", "/min"),
    ("spo2", "SpO₂", "%"),
    ("temperature", "Température", "°C"),
    ("systolic_bp", "Pression syst.", "mmHg"),
]


def badge(level):
    color = LEVEL_COLORS.get(level, "#6b7280")
    return (
        f"<span style='background:{color};color:white;padding:2px 10px;"
        f"border-radius:12px;font-size:0.8rem;font-weight:600'>{level}</span>"
    )


def format_allergies(value):
    if not value:
        return None
    if isinstance(value, list):
        names = [str(item) for item in value if str(item).strip()]
        return ", ".join(names) or None
    return str(value) or None


def fetch_ranking(limit=None):
    end = -1 if limit is None else limit - 1
    ranked = r.zrevrange("patient_risk", 0, end, withscores=True)
    if not ranked:
        return pd.DataFrame()
    pipe = r.pipeline()
    for patientunitstayid, _ in ranked:
        pipe.hgetall(f"patient:{patientunitstayid}")
    hashes = pipe.execute()
    rows = []
    for (patientunitstayid, score), h in zip(ranked, hashes):
        rows.append(
            {
                "Patient": patientunitstayid,
                "Niveau de risque": h.get("risk_level", "UNKNOWN"),
                "Score normalisé": round(float(score), 2),
                "MEWS brut": h.get("adapted_mews_score", ""),
                "Type de score": h.get("score_type", ""),
                "FC": h.get("heart_rate", ""),
                "FR": h.get("respiratory_rate", ""),
                "SpO₂": h.get("spo2", ""),
                "Temp": h.get("temperature", ""),
                "TA sys": h.get("systolic_bp", ""),
                "Unité": h.get("unittype", ""),
                "Âge": h.get("age", ""),
            }
        )
    return pd.DataFrame(rows)


def style_levels(df):
    def color(val):
        c = LEVEL_COLORS.get(val)
        return f"background-color:{c};color:white;font-weight:600" if c else ""

    return df.style.map(color, subset=["Niveau de risque"])


def tab_live(top_n=15):
    try:
        df_all = fetch_ranking()
        alerts = get_active_alerts()
    except Exception as exc:
        st.warning(f"Redis injoignable : {exc}")
        st.caption(
            "Démarrez Redis : `docker start healthtwin-redis`, puis actualisez."
        )
        return

    counts = (
        df_all["Niveau de risque"].value_counts().to_dict()
        if not df_all.empty
        else {}
    )
    k = st.columns(5)
    k[0].metric("Patients notés", len(df_all))
    k[1].metric("Critiques", counts.get("CRITICAL", 0))
    k[2].metric("Élevés", counts.get("HIGH", 0))
    k[3].metric("Moyens", counts.get("MEDIUM", 0))
    k[4].metric("Alertes actives", len(alerts))

    left, right = st.columns([3, 2])
    with left:
        st.subheader(f"Top {top_n} patients à risque")
        if df_all.empty:
            st.info("Aucun patient noté. Lancez le rejeu dans la barre latérale.")
        else:
            st.dataframe(
                style_levels(df_all.head(top_n)),
                use_container_width=True,
                hide_index=True,
            )
    with right:
        st.subheader("Distribution du risque")
        if df_all.empty:
            st.caption("—")
        else:
            dist = pd.Series(counts).reindex(LEVEL_ORDER).fillna(0).astype(int)
            st.bar_chart(dist)
        st.subheader("Alertes actives")
        if not alerts:
            st.success("Aucune alerte active.")
        else:
            rows = sorted(
                alerts, key=lambda a: int(a["alert_id"]), reverse=True
            )
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Alerte": a["alert_id"],
                            "Patient": a["patientunitstayid"],
                            "Sévérité": a.get("severity", ""),
                            "MEWS": a.get("mews", ""),
                            "Raison": a.get("reason", ""),
                        }
                        for a in rows
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )

    st.subheader("Vitales actuelles et MEWS d'un patient")
    if df_all.empty:
        st.info("Sélection indisponible : aucun patient noté.")
        return
    patientunitstayid = st.selectbox(
        "Patient", df_all["Patient"].tolist()[:500], key="live_patient"
    )
    patient = get_patient(patientunitstayid)
    if not patient:
        st.info("Patient introuvable dans Redis.")
        return
    m = st.columns(len(VITALS))
    for col, (field, label, unit) in zip(m, VITALS):
        val = patient.get(field)
        col.metric(label, f"{float(val):g} {unit}" if val else "—")
    st.markdown(
        f"Niveau : {badge(patient.get('risk_level', 'UNKNOWN'))} · "
        f"MEWS brut : {patient.get('adapted_mews_score') or '—'} · "
        f"Score normalisé : {patient.get('normalized_risk_score') or '—'} · "
        f"Type : {patient.get('score_type') or '—'}",
        unsafe_allow_html=True,
    )