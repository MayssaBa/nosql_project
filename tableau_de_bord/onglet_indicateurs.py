"""Onglet Indicateurs - agrégations MongoDB + Redis."""

import pandas as pd
import streamlit as st

import configuration
from stockage.mongo_dossiers_alertes import MongoStore
from stockage.redis_etat_courant import (
    get_active_alerts,
    alert_severity_counts,
    patients_at_high_risk,
    top_risk_patients,
)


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
                                "Analyses HIGH/CRITICAL": row["high_risk_analyses"],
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


def redis_ok():
    try:
        import socket

        with socket.create_connection(
            (configuration.REDIS_HOST, configuration.REDIS_PORT), timeout=3
        ):
            return True
    except OSError:
        return False