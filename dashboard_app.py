import streamlit as st
import pandas as pd
from redis_connection import r
from alerts import get_active_alerts, acknowledge_alert

st.set_page_config(
    page_title="HealthTwin | Patient Monitoring",
    page_icon="🩺",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Clean medical SaaS theme: white surfaces, teal accents, soft blue background.
st.markdown("""
<style>
    :root { --ink:#183344; --muted:#6b8290; --teal:#087f8c; --line:#e2edf0; --soft:#f3f9fa; }
    .stApp { background: #f6fafb; color: var(--ink); }
    [data-testid="stHeader"] { background: rgba(246,250,251,.92); }
    .block-container { padding-top: 1.6rem; padding-bottom: 2.4rem; max-width: 1500px; }
    [data-testid="stSidebar"] { background: #ffffff; border-right: 1px solid var(--line); }
    [data-testid="stSidebar"] h1 { color:#087f8c; }
    h1,h2,h3 { color:#183344; letter-spacing:-.025em; }
    p, label, [data-testid="stMarkdownContainer"] { color:#365263; }
    div[data-testid="stMetric"] {
        background:#ffffff; border:1px solid #e2edf0; border-radius:15px;
        padding:17px 18px; box-shadow:0 3px 12px rgba(28,75,91,.045);
    }
    div[data-testid="stMetricLabel"] { color:#6b8290; font-weight:600; }
    div[data-testid="stMetricValue"] { color:#183344; font-weight:750; }
    div[data-testid="stDataFrame"] { background:#fff; border:1px solid #e2edf0; border-radius:13px; }
    div[data-testid="stExpander"] { background:#fff; border:1px solid #e2edf0; border-radius:12px; }
    .hero { background:linear-gradient(115deg,#e7f6f6 0%,#f4fbfc 62%,#fff 100%);
        border:1px solid #d8ecee; border-radius:18px; padding:22px 25px; margin-bottom:20px; }
    .hero-kicker { color:#087f8c; text-transform:uppercase; letter-spacing:.11em; font-size:.76rem; font-weight:800; }
    .hero-title { color:#173b4b; font-size:1.9rem; font-weight:800; margin:.25rem 0; }
    .hero-sub { color:#5f7886; font-size:.98rem; margin:0; }
    .section-note { color:#718793; font-size:.86rem; margin-top:-8px; }
    .status-dot { display:inline-block; width:8px; height:8px; background:#16a36a; border-radius:50%; margin-right:7px; }
    .sidebar-foot { color:#7b909a; font-size:.78rem; line-height:1.5; }
    button[kind="primary"] { background:#087f8c; border-color:#087f8c; }
    button[kind="primary"]:hover { background:#066b76; border-color:#066b76; }
</style>
""", unsafe_allow_html=True)


def get_patients():
    rows = []
    for key in r.scan_iter("patient:*", count=500):
        patient_id = key.split(":", 1)[1]
        data = r.hgetall(key)
        if not data:
            continue
        data["patient_id"] = patient_id
        score = r.zscore("patient_risk", patient_id)
        data["ranking_score"] = float(score) if score is not None else None
        rows.append(data)
    return rows


def get_alerts():
    alerts = get_active_alerts()
    for alert in alerts:
        reason = alert.get("reason", "")
        # The replay process marks PARTIAL alerts in the reason string.
        alert["score_type"] = "PARTIAL" if "(PARTIAL score:" in reason else "FULL"
    return alerts


def numeric_column(frame, name):
    if name in frame.columns:
        frame[name] = pd.to_numeric(frame[name], errors="coerce")
    return frame


if "refresh_count" not in st.session_state:
    st.session_state.refresh_count = 0

with st.sidebar:
    st.markdown("# 🩺 HealthTwin")
    st.caption("Patient monitoring workspace")
    st.markdown("---")
    if st.button("↻  Refresh dashboard", use_container_width=True, type="primary"):
        st.session_state.refresh_count += 1
        st.rerun()
    st.markdown("**Dashboard navigation**")
    st.caption("Overview · Patient ranking · Alerts · Patient details")
    st.markdown("---")
    st.markdown("**Connection status**")
    try:
        r.ping()
        st.markdown('<span class="status-dot"></span>Redis connected', unsafe_allow_html=True)
    except Exception as exc:
        st.error("Redis is unavailable")
        st.code(str(exc))
        st.info("Start your Redis Docker container, then refresh this page.")
        st.stop()
    st.markdown("---")
    st.markdown('<div class="sidebar-foot">HealthTwin is an educational decision-support prototype. It is not intended for clinical diagnosis or treatment decisions.</div>', unsafe_allow_html=True)

st.markdown("""
<div class="hero">
  <div class="hero-kicker">Redis monitoring · Live workspace</div>
  <div class="hero-title">Patient Monitoring Overview</div>
  <p class="hero-sub">A clear view of patient risk, score completeness, and active alerts.</p>
</div>
""", unsafe_allow_html=True)

try:
    patients = get_patients()
    alerts = get_alerts()
except Exception as exc:
    st.error(f"Could not read dashboard data from Redis: {exc}")
    st.stop()

patient_df = pd.DataFrame(patients)
if patient_df.empty:
    patient_df = pd.DataFrame(columns=[
        "patient_id", "adapted_mews_score", "normalized_risk_score",
        "risk_level", "score_type", "ranking_score"
    ])
for col, default in (("risk_level", "UNKNOWN"), ("score_type", "UNKNOWN")):
    if col not in patient_df.columns:
        patient_df[col] = default
    patient_df[col] = patient_df[col].fillna(default).astype(str).str.upper()
patient_df = numeric_column(patient_df, "ranking_score")
patient_df = numeric_column(patient_df, "adapted_mews_score")
patient_df = numeric_column(patient_df, "normalized_risk_score")

ranked = patient_df[patient_df["ranking_score"].notna()].copy().sort_values("ranking_score", ascending=False)
critical_count = int((patient_df["risk_level"] == "CRITICAL").sum())
high_count = int((patient_df["risk_level"] == "HIGH").sum())
partial_count = int((patient_df["score_type"] == "PARTIAL").sum())
incomplete_count = int((patient_df["score_type"] == "INCOMPLETE").sum())

# Summary metrics
m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Patients monitored", f"{len(patient_df):,}", help="Patient hashes currently stored in Redis.")
m2.metric("Critical risk", f"{critical_count:,}")
m3.metric("High risk", f"{high_count:,}")
m4.metric("Partial scores", f"{partial_count:,}")
m5.metric("Active alerts", f"{len(alerts):,}")

st.markdown("### Patient risk and score overview")
st.markdown('<div class="section-note">Patients with usable scores are ranked by their normalized score in the Redis Sorted Set.</div>', unsafe_allow_html=True)
left, right = st.columns([1.55, 1], gap="large")

with left:
    st.markdown("#### Risk ranking")
    filter_cols = st.columns([1, 1.2])
    with filter_cols[0]:
        risk_options = ["ALL"] + sorted(patient_df["risk_level"].dropna().unique().tolist())
        selected_risk = st.selectbox("Risk level", risk_options, index=0)
    with filter_cols[1]:
        patient_search = st.text_input("Find patient", placeholder="Search patient ID")

    filtered = ranked.copy()
    if selected_risk != "ALL":
        filtered = filtered[filtered["risk_level"] == selected_risk]
    if patient_search.strip():
        filtered = filtered[filtered["patient_id"].astype(str).str.contains(patient_search.strip(), case=False, na=False)]

    if filtered.empty:
        st.info("No ranked patients match these filters.")
    else:
        display = pd.DataFrame({
            "Patient ID": filtered["patient_id"].astype(str),
            "Raw score": filtered["adapted_mews_score"].map(lambda x: "—" if pd.isna(x) else f"{x:g}"),
            "Normalized": filtered["normalized_risk_score"].map(lambda x: "—" if pd.isna(x) else f"{x:.2f}"),
            "Risk level": filtered["risk_level"],
            "Score type": filtered["score_type"],
            "Ranking score": filtered["ranking_score"].map(lambda x: f"{x:.2f}"),
        })
        st.dataframe(display, use_container_width=True, hide_index=True, height=370)
        st.caption(f"Showing {len(filtered):,} of {len(ranked):,} ranked patients.")

with right:
    st.markdown("#### Risk distribution")
    if patient_df.empty:
        st.info("Patient records will appear here after data is loaded into Redis.")
    else:
        risk_order = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "NORMAL", "INCOMPLETE", "UNKNOWN"]
        risk_counts = patient_df["risk_level"].value_counts().reindex(risk_order).dropna()
        st.bar_chart(risk_counts, color="#1595a3", height=205)
        st.markdown("#### Score completeness")
        type_order = ["FULL", "PARTIAL", "INCOMPLETE", "UNKNOWN"]
        type_counts = patient_df["score_type"].value_counts().reindex(type_order).dropna()
        st.bar_chart(type_counts, color="#58a6a6", height=175)
        st.caption(f"{incomplete_count:,} patients currently have incomplete scores.")

st.markdown("---")
st.markdown("### Active alerts")
st.markdown('<div class="section-note">Acknowledge an alert to remove it from the active alert list in Redis.</div>', unsafe_allow_html=True)
if not alerts:
    st.success("No active alerts right now.")
else:
    for alert in alerts:
        alert_id = str(alert.get("alert_id", ""))
        severity = str(alert.get("severity", "UNKNOWN")).upper()
        score_type = alert.get("score_type", "UNKNOWN")
        heading = f"{severity}  ·  Alert #{alert_id}  ·  Patient {alert.get('patient_id', 'N/A')}  ·  {score_type} score"
        with st.expander(heading, expanded=(severity == "CRITICAL")):
            a, b, c = st.columns(3)
            a.metric("Raw score", alert.get("mews", "N/A"))
            b.metric("Severity", severity)
            c.metric("Score type", score_type)
            st.write("**Alert reason**")
            st.write(alert.get("reason", "No reason provided"))
            if st.button("Acknowledge alert", key=f"ack_{alert_id}"):
                if acknowledge_alert(alert_id):
                    st.success(f"Alert #{alert_id} acknowledged.")
                    st.rerun()
                st.error("Could not acknowledge this alert.")

st.markdown("---")
st.markdown("### Patient details")
st.markdown('<div class="section-note">Search for a patient to inspect their demographics, latest measurements, and risk score.</div>', unsafe_allow_html=True)
ids = sorted(patient_df["patient_id"].astype(str).tolist()) if not patient_df.empty else []
lookup_id = st.text_input("Patient ID", placeholder="Enter a patient ID, for example 151179", key="patient_lookup")
if lookup_id.strip():
    details = r.hgetall(f"patient:{lookup_id.strip()}")
    if not details:
        st.warning("Patient not found in Redis. Check the ID and try again.")
    else:
        score = r.zscore("patient_risk", lookup_id.strip())
        d1, d2, d3, d4 = st.columns(4)
        d1.metric("Raw score", details.get("adapted_mews_score") or "—")
        d2.metric("Normalized score", details.get("normalized_risk_score") or "—")
        d3.metric("Risk level", details.get("risk_level", "UNKNOWN"))
        d4.metric("Score type", details.get("score_type", "UNKNOWN"))
        details_df = pd.DataFrame([{"Field": key.replace("_", " ").title(), "Value": value} for key, value in details.items()])
        st.dataframe(details_df, use_container_width=True, hide_index=True)
        st.caption(f"Redis Sorted Set ranking score: {score if score is not None else 'Not currently ranked'}")

st.markdown("---")
st.caption("HealthTwin · Redis patient monitoring interface · Use Refresh dashboard to retrieve the latest Redis values.")
