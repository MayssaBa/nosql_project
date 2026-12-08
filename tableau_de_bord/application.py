"""HealthTwin - tableau de bord Streamlit (5 onglets).
import pandas as pd
import configuration

from stockage.mongo_dossiers_alertes import MongoStore
from traitement.rejeu_mesures import replay

from tableau_de_bord.onglet_live import tab_live
from tableau_de_bord.onglet_historique import tab_historique
from tableau_de_bord.onglet_dossier_patient import tab_dossier_patient
from tableau_de_bord.onglet_alertes import tab_alertes
from tableau_de_bord.onglet_indicateurs import tab_indicateurs
import socket
import pandas as pd
import streamlit as st
import configuration

from stockage.mongo_dossiers_alertes import MongoStore
from traitement.rejeu_mesures import replay

from tableau_de_bord.onglet_live import tab_live
from tableau_de_bord.onglet_historique import tab_historique
from tableau_de_bord.onglet_dossier_patient import tab_dossier_patient
from tableau_de_bord.onglet_alertes import tab_alertes
from tableau_de_bord.onglet_indicateurs import tab_indicateurs

st.set_page_config(page_title="HealthTwin", page_icon="🩺", layout="wide")


def redis_ok():
    try:
        with socket.create_connection(
            (configuration.REDIS_HOST, configuration.REDIS_PORT), timeout=3
        ):
            return True
    except OSError:
        return False


def open_mongo_store():
    store = None
    try:
        store = MongoStore(server_selection_timeout_ms=3000)
        store.client.admin.command("ping")
        return store
    except Exception:
        if store is not None:
            try:
                store.close()
            except Exception:
                pass
        return None

import streamlit as st
import configuration

Lancer depuis la racine du depot :
    py -m streamlit run tableau_de_bord/application.py
"""
import socket
"""HealthTwin - tableau de bord Streamlit (5 onglets).

Lancer depuis la racine du depot :
    py -m streamlit run tableau_de_bord/application.py
"""

import socket

import pandas as pd
import streamlit as st

import configuration
from stockage.cassandra_historique import VitalsStore
from stockage.mongo_dossiers_alertes import MongoStore
from stockage.redis_etat_courant import (
    acknowledge_alert,
    alert_severity_counts,
    get_active_alerts,
    get_patient,
    load_patients,
    patients_at_high_risk,
    r,
    reset_redis,
    top_risk_patients,
)
from traitement.rejeu_mesures import replay

st.set_page_config(page_title="HealthTwin", page_icon="🩺", layout="wide")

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
CASSANDRA_SIGNALS = [
    ("hr", "Fréq. cardiaque (hr)"),
    ("rr", "Fréq. resp. (rr)"),
    ("spo2", "SpO₂ (spo2)"),
    ("temp", "Température (temp)"),
    ("sbp", "Pression syst. (sbp)"),
]
ACKED_BY_DEFAULT = "infirmier_demo"


# ---------- helpers ----------
def redis_ok():
    try:
        with socket.create_connection(
            (configuration.REDIS_HOST, configuration.REDIS_PORT),
            timeout=3,
        ):
            return True
    except OSError:
        return False


def open_mongo_store():
    store = None
    try:
        store = MongoStore(server_selection_timeout_ms=3000)
        store.client.admin.command("ping")
        return store
    except Exception:
        if store is not None:
            try:
                store.close()
            except Exception:
                pass
        return None


def open_vitals_store():
    try:
        return VitalsStore(connect_timeout=5, control_connection_timeout=5)
    except Exception:
        return None


def badge(level):
    color = LEVEL_COLORS.get(level, "#6b7280")
    return (
        f"<span style='background:{color};color:white;padding:2px 10px;"
        f"border-radius:12px;font-size:0.8rem;font-weight:600'>{level}</span>"
    )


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


def format_allergies(value):
    if not value:
        return None
    if isinstance(value, list):
        names = [str(item) for item in value if str(item).strip()]
        return ", ".join(names) or None
    return str(value) or None


# ---------- sidebar ----------
st.sidebar.title("🩺 HealthTwin")

if redis_ok():
    st.sidebar.success("Redis : connecté")
else:
    st.sidebar.error("Redis : injoignable (localhost:6379)")

st.sidebar.subheader("Vue live")
auto = st.sidebar.toggle("Actualisation automatique", value=True)
interval = st.sidebar.slider(
    "Actualiser toutes les (s)", 2, 30, 5, disabled=not auto
)
top_n = st.sidebar.slider("Patients au classement", 5, 100, 15)

st.sidebar.subheader("Rejeu de simulation")
max_events = st.sidebar.number_input(
    "Événements max",
    min_value=100,
    max_value=500000,
    value=1000,
    step=500,
    key="max_events",
)
speed = st.sidebar.number_input(
    "Vitesse (0 = instantané)",
    min_value=0.0,
    value=0.0,
    step=60.0,
    key="replay_speed",
)

c1, c2 = st.sidebar.columns(2)
run_clicked = c1.button(
    "▶ Lancer le rejeu",
    use_container_width=True,
    type="primary",
    key="run_replay",
)
reset_clicked = c2.button(
    "🗑 Réinitialiser", use_container_width=True, key="reset_redis"
)

if reset_clicked:
    reset_redis()
    st.sidebar.success("Redis réinitialisé.")

if run_clicked:
    try:
        with st.spinner(
            f"Chargement des patients et rejeu de {int(max_events)} événements..."
        ):
            vitals_path = configuration.VITALS_CSV
            ids = set(
                pd.read_csv(
                    vitals_path,
                    usecols=[configuration.CSV_ID_COLUMN],
                )[configuration.CSV_ID_COLUMN].astype(str)
            )
            load_patients(configuration.PATIENTS_CSV, only_ids=ids)
            stats = replay(vitals_path, speed, int(max_events))
        st.sidebar.success("Rejeu terminé.")
        st.session_state["replay_errors"] = stats["errors"]
    except Exception as exc:
        st.sidebar.error(f"Échec du rejeu : {exc}")

if "replay_errors" in st.session_state:
    err = st.session_state["replay_errors"]
    st.sidebar.caption(
        f"Erreurs base — Redis={err['redis']} · "
        f"Cassandra={err['cassandra']} · MongoDB={err['mongodb']}"
    )


# ---------- onglet 1 : Live (Redis) ----------
def tab_live():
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


# ---------- onglet 2 : Historique (Cassandra) ----------
def tab_historique():
    store = open_vitals_store()
    if store is None:
        st.warning("Cassandra injoignable : onglet Historique indisponible.")
        st.caption(
            "Démarrez Cassandra : `docker start healthtwin-cassandra`, "
            "puis actualisez."
        )
        return
    try:
        stays = sorted(store.list_stays())
        if not stays:
            st.info(
                "Aucun séjour dans Cassandra. Lancez le rejeu dans la barre latérale."
            )
            return
        patientunitstayid = st.selectbox(
            "Séjour (patientunitstayid)", stays, key="hist_stay"
        )
        rows = store.get_all(patientunitstayid)
        if not rows:
            st.info("Aucune mesure pour ce séjour.")
            return
        df = pd.DataFrame(rows)
        selected = st.multiselect(
            "Signaux affichés",
            [code for code, _ in CASSANDRA_SIGNALS],
            default=["hr", "spo2"],
            format_func=lambda code: dict(CASSANDRA_SIGNALS)[code],
            key="hist_signals",
        )
        st.subheader("Courbes (mesures brutes)")
        if selected:
            df[selected] = df[selected].apply(pd.to_numeric, errors="coerce")
            st.line_chart(df.set_index("offset_min")[selected])
        else:
            st.caption("Sélectionnez au moins un signal.")

        st.subheader("Agrégation 15 minutes")
        windows = store.aggregate_stay_windows(
            patientunitstayid, window_minutes=15
        )
        if windows.empty:
            st.info("Aucune fenêtre agrégée.")
        else:
            st.dataframe(windows, use_container_width=True, hide_index=True)
            st.caption(
                f"{len(windows)} fenêtres de 15 min · {len(df)} mesures "
                f"pour le séjour {patientunitstayid}."
            )
    except Exception as exc:
        st.warning(f"Cassandra : lecture impossible ({exc}).")
    finally:
        try:
            store.close()
        except Exception:
            pass


# ---------- onglet 3 : Dossier patient (Mongo) ----------
def tab_dossier(mongo):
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
                + (
                    ", ".join(f"{k}={v}" for k, v in measurements.items())
                    if measurements
                    else "—"
                )
            )
            factors = analysis.get("explanatory_factors") or []
            st.write(
                "Facteurs explicatifs : "
                + (", ".join(map(str, factors)) if factors else "aucun enregistré")
            )
            st.write(f"Qualité : {analysis.get('quality_indicators') or '—'}")
            st.write(f"Règle : {analysis.get('rule_version') or '—'}")


# ---------- onglet 4 : Alertes (Mongo) ----------
def tab_alertes(mongo):
    if mongo is None:
        st.warning("MongoDB injoignable : onglet Alertes indisponible.")
        st.caption(
            "Démarrez MongoDB : `docker start healthtwin-mongo`, puis actualisez."
        )
        return
    if "ack_result" in st.session_state:
        st.success(st.session_state.pop("ack_result"))

    f1, f2, f3 = st.columns([1, 1, 2])
    status_label = f1.selectbox(
        "Statut", ["Tous", "OPEN", "ACKNOWLEDGED"], key="filter_status"
    )
    priority_label = f2.selectbox(
        "Priorité",
        ["Toutes", "CRITICAL", "HIGH", "MEDIUM", "LOW"],
        key="filter_priority",
    )
    patient_txt = f3.text_input(
        "Patient (patientunitstayid, vide = tous)", key="filter_patient"
    )
    status = None if status_label == "Tous" else status_label
    priority = None if priority_label == "Toutes" else priority_label
    patient = int(patient_txt) if patient_txt.strip().isdigit() else None

    try:
        alerts = mongo.list_alerts(status=status, priority=priority, patient=patient)
    except Exception as exc:
        st.warning(f"MongoDB : lecture des alertes impossible ({exc}).")
        return
    if not alerts:
        st.info("Aucune alerte ne correspond aux filtres.")
        return

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Alerte": a.get("alert_id"),
                    "Patient": a.get("patientunitstayid"),
                    "Priorité": a.get("priority"),
                    "MEWS": a.get("mews"),
                    "Statut": a.get("status"),
                    "Créée (simulée)": a.get("created_at"),
                }
                for a in alerts
            ]
        ),
        use_container_width=True,
        hide_index=True,
    )

    labels = [
        f"#{a['alert_id']} · patient {a['patientunitstayid']} · {a['priority']}"
        for a in alerts
    ]
    selected = st.selectbox("Alerte à détailler", labels, key="alert_detail")
    alert = alerts[labels.index(selected)]

    d1, d2 = st.columns(2)
    with d1:
        st.markdown("**Détail**")
        st.write(
            f"Statut : {alert.get('status')} · Type : {alert.get('type')} · "
            f"Règle : {alert.get('rule_version')}"
        )
        st.write(
            f"MEWS : {alert.get('mews')} · Score : {alert.get('score_type')}"
        )
        st.write(f"Fenêtre : t+{alert.get('window_start')} min")
        st.write(
            "Raisons : "
            + (", ".join(alert.get("reasons") or []) or "—")
        )
        st.write(f"Vitales : {alert.get('vitals_snapshot') or '—'}")
    with d2:
        st.markdown("**Chronologie**")
        st.write(f"Créée (simulée) : {alert.get('created_at')}")
        st.write(f"Créée (réelle) : {alert.get('created_real_at')}")
        st.write(
            f"Acquittée le : {alert.get('acked_at') or '—'} · "
            f"par : {alert.get('acked_by') or '—'}"
        )
        st.write(f"Analyse liée : {alert.get('analysis_ref') or '—'}")

    ack_by = st.text_input(
        "Acquitté par", value=ACKED_BY_DEFAULT, key="ack_by"
    )
    if st.button(
        "Acquitter l'alerte (MongoDB + Redis)", key=f"ack_{alert['alert_id']}"
    ):
        messages = []
        try:
            if mongo.acknowledge_alert(alert["alert_id"], acked_by=ack_by):
                messages.append(
                    "MongoDB : alerte passée à ACKNOWLEDGED, action journalisée."
                )
            else:
                messages.append("MongoDB : alerte déjà acquittée ou absente.")
        except Exception as exc:
            messages.append(f"MongoDB : acquittement impossible ({exc}).")
        try:
            if acknowledge_alert(alert["alert_id"]):
                messages.append(
                    "Redis : alerte acquittée et retirée des alertes actives."
                )
            else:
                messages.append("Redis : alerte absente de l'état courant.")
        except Exception as exc:
            messages.append(f"Redis : acquittement impossible ({exc}).")
        st.session_state["ack_result"] = " ".join(messages)
        st.rerun()

    st.subheader("Historique des actions infirmières")
    try:
        actions = list(
            mongo.nurse_actions.find({"alert_id": alert["alert_id"]}).sort(
                "ts", 1
            )
        )
    except Exception as exc:
        st.warning(f"MongoDB : historique indisponible ({exc}).")
        actions = []
    if not actions:
        st.caption("Aucune action enregistrée pour cette alerte.")
    for action in actions:
        st.write(
            f"- {action.get('ts')} · {action.get('action')} · "
            f"{action.get('actor') or '—'}"
        )


# ---------- onglet 5 : Indicateurs (Mongo + Redis) ----------
def tab_indicateurs(mongo):
    st.subheader("MongoDB — agrégations")
    if mongo is None:
        st.warning("MongoDB injoignable : agrégations indisponibles.")
    else:
        try:
            st.markdown("**Alertes par priorité et statut**")
            combo = mongo.count_alerts_by_priority_and_status()
            if combo:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Priorité": row["_id"]["priority"],
                                "Statut": row["_id"]["status"],
                                "Nombre": row["count"],
                            }
                            for row in combo
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("Aucune alerte dans MongoDB.")

            st.markdown("**Délai d'acquittement**")
            delay = mongo.acknowledgement_delay_stats()
            m = st.columns(5)
            m[0].metric("Acquittées", delay["acked"])
            m[1].metric("Jamais acquittées", delay["never_acked"])
            m[2].metric("Sans created_real_at", delay["missing_created_real_at"])
            m[3].metric(
                "Délai moyen (s)",
                round(delay["mean_ms"] / 1000, 1)
                if delay["mean_ms"] is not None
                else "—",
            )
            m[4].metric(
                "Délai médian (s)",
                round(delay["median_ms"] / 1000, 1)
                if delay["median_ms"] is not None
                else "—",
            )

            st.markdown("**Top 10 des séjours par MEWS**")
            top = mongo.top_stays_by_mews(10)
            if top:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Séjour": row["_id"],
                                "MEWS max": row["max_mews"],
                                "Analyses HIGH/CRITICAL": row[
                                    "high_risk_analyses"
                                ],
                            }
                            for row in top
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("Aucune analyse dans MongoDB.")

            st.markdown("**Alertes par heure (timeline simulée)**")
            hours = mongo.alerts_by_hour()
            if len(hours) > 1:
                st.bar_chart(
                    pd.Series({row["_id"]: row["count"] for row in hours})
                )
            else:
                st.caption(
                    "Distribution dégénérée (0 ou 1 heure) : graphique masqué."
                )
        except Exception as exc:
            st.warning(f"MongoDB : agrégations impossibles ({exc}).")

    st.subheader("Redis — compteurs")
    if not redis_ok():
        st.warning("Redis injoignable : compteurs indisponibles.")
        return
    try:
        active = get_active_alerts()
        severity = alert_severity_counts()
        high_risk = patients_at_high_risk()
        scored = top_risk_patients(10000)
        c = st.columns(4)
        c[0].metric("Patients notés", len(scored))
        c[1].metric("Alertes actives", len(active))
        c[2].metric("Patients à risque (≥ 5)", len(high_risk))
        c[3].metric("Critiques actives", severity.get("CRITICAL", 0))
        st.caption(
            "Alertes actives par sévérité : "
            + " · ".join(f"{k}={v}" for k, v in severity.items())
        )
    except Exception as exc:
        st.warning(f"Redis : compteurs impossibles ({exc}).")


# ---------- principal (auto-actualisé) ----------
@st.fragment(run_every=interval if auto else None)
def dashboard():
    st.title("HealthTwin — tableau de bord ICU")
    mongo = open_mongo_store()
    try:
        tabs = st.tabs(
            [
                "🔴 Live (Redis)",
                "📈 Historique (Cassandra)",
                "👤 Dossier patient (Mongo)",
                "🚨 Alertes (Mongo)",
                "📊 Indicateurs (Mongo + Redis)",
            ]
        )
        with tabs[0]:
            tab_live()
        with tabs[1]:
            tab_historique()
        with tabs[2]:
            tab_dossier(mongo)
        with tabs[3]:
            tab_alertes(mongo)
        with tabs[4]:
            tab_indicateurs(mongo)
    finally:
        if mongo is not None:
            try:
                mongo.close()
            except Exception:
                pass


dashboard()
