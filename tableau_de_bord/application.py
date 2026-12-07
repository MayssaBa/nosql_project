"""HealthTwin - tableau de bord Streamlit.

Lancer depuis la racine du depot :
    python -m streamlit run tableau_de_bord/application.py
"""

import socket

import pandas as pd
import streamlit as st

import configuration
from stockage.mongo_dossiers_alertes import MongoStore
from stockage.redis_etat_courant import (
    acknowledge_alert,
    get_active_alerts,
    get_patient,
    load_patients,
    r,
    reset_redis,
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
    ("heart_rate", "Heart rate", "bpm"),
    ("respiratory_rate", "Resp. rate", "/min"),
    ("spo2", "SpO₂", "%"),
    ("temperature", "Temperature", "°C"),
    ("systolic_bp", "Systolic BP", "mmHg"),
]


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
                "Risk level": h.get("risk_level", "UNKNOWN"),
                "Normalized": round(float(score), 2),
                "Raw MEWS": h.get("adapted_mews_score", ""),
                "Score type": h.get("score_type", ""),
                "HR": h.get("heart_rate", ""),
                "RR": h.get("respiratory_rate", ""),
                "SpO₂": h.get("spo2", ""),
                "Temp": h.get("temperature", ""),
                "SBP": h.get("systolic_bp", ""),
                "Unit": h.get("unittype", ""),
                "Age": h.get("age", ""),
            }
        )
    return pd.DataFrame(rows)


def style_levels(df):
    def color(val):
        c = LEVEL_COLORS.get(val)
        return f"background-color:{c};color:white;font-weight:600" if c else ""

    return df.style.map(color, subset=["Risk level"])


# ---------- sidebar ----------
st.sidebar.title("🩺 HealthTwin")

if redis_ok():
    st.sidebar.success("Redis connected")
else:
    st.sidebar.error("Cannot connect to Redis (localhost:6379)")
    st.title("HealthTwin")
    st.error(
        "Start Redis first, e.g. `docker start healthtwin-redis`, then refresh."
    )
    st.stop()

st.sidebar.subheader("Live view")
auto = st.sidebar.toggle("Auto-refresh", value=True)
interval = st.sidebar.slider("Refresh every (s)", 2, 30, 5, disabled=not auto)
top_n = st.sidebar.slider("Patients in ranking", 5, 100, 15)

st.sidebar.subheader("Replay simulation")
max_events = st.sidebar.number_input(
    "Max events", min_value=100, max_value=500000, value=1000, step=500
)
speed = st.sidebar.number_input(
    "Speed (0 = instant)", min_value=0.0, value=0.0, step=60.0
)

c1, c2 = st.sidebar.columns(2)
run_clicked = c1.button("▶ Run replay", use_container_width=True, type="primary")
reset_clicked = c2.button("🗑 Reset", use_container_width=True)

if reset_clicked:
        reset_redis()

if run_clicked:

    with st.spinner(
        f"Loading patients and replaying {int(max_events)} events "
        "(reading the large CSVs can take a moment)..."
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
    st.sidebar.success("Replay finished.")
    if any(stats["errors"].values()):
        details = ", ".join(
            f"{name}={count}"
            for name, count in stats["errors"].items()
            if count
        )
        st.sidebar.warning(f"Database errors: {details}")


# ---------- main (auto-refreshing) ----------
@st.fragment(run_every=interval if auto else None)
def dashboard():
    st.title("HealthTwin – ICU Risk Dashboard")

    df_all = fetch_ranking()
    alerts = get_active_alerts()

    # KPIs
    counts = (
        df_all["Risk level"].value_counts().to_dict() if not df_all.empty else {}
    )
    k = st.columns(5)
    k[0].metric("Scored patients", len(df_all))
    k[1].metric("Critical", counts.get("CRITICAL", 0))
    k[2].metric("High", counts.get("HIGH", 0))
    k[3].metric("Medium", counts.get("MEDIUM", 0))
    k[4].metric("Active alerts", len(alerts))

    if df_all.empty:
        st.info("No scored patients yet. Use **Run replay** in the sidebar.")
        return

    tab_rank, tab_alerts, tab_patient = st.tabs(
        ["Top risk", "Alerts", "Patient detail"]
    )

    # --- Top risk ---
    with tab_rank:
        left, right = st.columns([3, 1])
        with left:
            st.subheader(f"Top {top_n} patients by risk")
            st.dataframe(
                style_levels(df_all.head(top_n)),
                use_container_width=True,
                hide_index=True,
            )
        with right:
            st.subheader("Risk distribution")
            dist = pd.Series(counts).reindex(LEVEL_ORDER).fillna(0).astype(int)
            st.bar_chart(dist)
            partial = int((df_all["Score type"] == "PARTIAL").sum())
            st.caption(
                f"{partial} score(s) are PARTIAL (temperature missing, "
                "normalized to the full scale)."
            )

    # --- Alerts ---
    with tab_alerts:
        st.subheader("Active alerts")
        if not alerts:
            st.success("No active alerts.")
        for a in sorted(alerts, key=lambda x: int(x["alert_id"]), reverse=True)[:50]:
            reason = a.get("reason", "")
            score_type = "PARTIAL" if "(PARTIAL score:" in reason else "FULL"
            cols = st.columns([1, 2, 2, 6, 2])
            cols[0].write(f"#{a['alert_id']}")
            cols[1].write(f"Patient {a['patientunitstayid']}")
            cols[2].markdown(badge(a.get("severity", "")), unsafe_allow_html=True)
            cols[3].write(
                f"{reason}  \n_MEWS {a.get('mews', 'N/A')} · {score_type}_"
            )
            if cols[4].button("Acknowledge", key=f"ack_{a['alert_id']}"):
                redis_ack = False
                try:
                    redis_ack = acknowledge_alert(a["alert_id"])
                except Exception as exc:
                    st.warning(f"Redis acknowledgement failed: {exc}")

                mongo_ack = False
                mongo = open_mongo_store()
                if mongo is not None:
                    try:
                        mongo_ack = mongo.acknowledge_alert(a["alert_id"])
                    except Exception as exc:
                        st.warning(f"MongoDB acknowledgement failed: {exc}")
                    finally:
                        mongo.close()
                else:
                    st.warning("MongoDB unavailable; acknowledged in Redis only.")

                if redis_ack or mongo_ack:
                    st.rerun(scope="fragment")

    # --- Patient detail ---
    with tab_patient:
        options = df_all["Patient"].tolist()[:500]
        patientunitstayid = st.selectbox(
            "Patient", options, key="patient_select"
        )
        p = get_patient(patientunitstayid)
        if p:
            level = p.get("risk_level", "UNKNOWN")
            st.markdown(
                f"### Patient {patientunitstayid} &nbsp; {badge(level)}",
                unsafe_allow_html=True,
            )
            m = st.columns(len(VITALS))
            for col, (field, label, unit) in zip(m, VITALS):
                val = p.get(field)
                col.metric(label, f"{float(val):g} {unit}" if val else "—")

            a1, a2 = st.columns(2)
            with a1:
                st.markdown("**Score**")
                st.write(f"Raw MEWS: {p.get('adapted_mews_score', 'N/A')}")
                st.write(f"Normalized: {p.get('normalized_risk_score', 'N/A')}")
                st.write(f"Score type: {p.get('score_type', 'UNKNOWN')}")
                st.write(f"Missing fields: {p.get('score_missing_fields') or 'none'}")
                st.write(f"Invalid fields: {p.get('score_invalid_fields') or 'none'}")
            with a2:
                st.markdown("**Data quality & profile**")
                st.progress(
                    min(float(p.get("data_completeness_pct", 0)) / 100, 1.0),
                    text=f"Completeness {p.get('data_completeness_pct', '0')}%",
                )
                st.progress(
                    min(float(p.get("data_validity_pct", 0)) / 100, 1.0),
                    text=f"Validity {p.get('data_validity_pct', '0')}%",
                )
                st.write(
                    f"{p.get('gender', '?')}, age {p.get('age', '?')} · "
                    f"{p.get('unittype', '?')}"
                )
                st.write(f"Diagnosis: {p.get('apacheadmissiondx', 'N/A')}")
                st.write(
                    f"Hospital {p.get('hospitalid', '?')} · Ward {p.get('wardid', '?')}"
                )
                st.write(f"Last update offset: {p.get('last_update_offset', 'N/A')} min")


dashboard()
