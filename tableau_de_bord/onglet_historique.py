"""Onglet Historique - affichage des mesures depuis Cassandra."""

from turtle import st

import pandas as pd

import configuration
from stockage.cassandra_historique import VitalsStore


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


# Helper used by the module - import from application.py or define locally
def open_vitals_store():
    try:
        from stockage.cassandra_historique import VitalsStore as _Store

        return _Store(connect_timeout=5, control_connection_timeout=5)
    except Exception:
        return None

# CASSANDRA_SIGNALS defined at module level for use in tab_historique
CASSANDRA_SIGNALS = [
    ("hr", "Fréq. cardiaque (hr)"),
    ("rr", "Fréq. resp. (rr)"),
    ("spo2", "SpO₂ (spo2)"),
    ("temp", "Température (temp)"),
    ("sbp", "Pression syst. (sbp)"),
]