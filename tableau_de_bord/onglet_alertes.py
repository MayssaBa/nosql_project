"""Onglet Alertes - affichage et gestion des alertes depuis MongoDB."""

import pandas as pd
import streamlit as st

import configuration
from stockage.mongo_dossiers_alertes import MongoStore
from stockage.redis_etat_courant import acknowledge_alert

ACKED_BY_DEFAULT = "infirmier_demo"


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

    labels = [f"#{a['alert_id']} · patient {a['patientunitstayid']} · {a['priority']}" for a in alerts]
    selected = st.selectbox("Alerte à détailler", labels, key="alert_detail")
    alert = alerts[labels.index(selected)]

    d1, d2 = st.columns(2)
    with d1:
        st.markdown("**Détail**")
        st.write(
            f"Statut : {alert.get('status')} · Type : {alert.get('type')} · "
            f"Règle : {alert.get('rule_version')}"
        )
        st.write(f"MEWS : {alert.get('mews')} · Score : {alert.get('score_type')}")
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

    ack_by = st.text_input("Acquitté par", value=ACKED_BY_DEFAULT, key="ack_by")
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
        actions = mongo.get_alert_actions(alert["alert_id"])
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