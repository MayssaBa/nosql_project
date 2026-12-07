"""Rejeu des mesures et point d'entree en ligne de commande.

Usage:
    python -m traitement.rejeu_mesures --reset
    python -m traitement.rejeu_mesures --speed 0 --max-events 5000
"""

import argparse
import csv
import math
import socket
import sys
import time
from datetime import datetime, timezone

import pandas as pd

import configuration
from metier.format_evenement import build_event
from metier.qualite_donnees import validate_measurements
from metier.score_mews import calculate_adapted_mews
from stockage.cassandra_historique import VitalsStore
from stockage.mongo_dossiers_alertes import MongoStore
from stockage.redis_etat_courant import (
    alert_reason,
    build_alert_doc,
    check_connection,
    create_alert,
    get_active_alerts,
    get_patient,
    load_patients,
    next_alert_id,
    r,
    reset_redis,
    top_risk_patients,
    update_patient_vitals,
)


ALERT_DEDUP_KEY = "replay_alert_dedup"
RULE_VERSION = "MEWS_v1"
ALERT_TYPE = "MEWS"

# Severity order used to decide whether a patient got worse
SEVERITY = configuration.SEVERITY

REDIS_CONNECT_TIMEOUT_SECONDS = 3
DB_CONNECT_TIMEOUT_SECONDS = 5
MONGO_SERVER_SELECTION_TIMEOUT_MS = 3000


def _record_error(errors, database, exc, context=None):
    errors[database] += 1
    suffix = f" ({context})" if context else ""
    print(f"{database} error{suffix}: {exc}", file=sys.stderr)


def _redis_reachable():
    try:
        with socket.create_connection(
            (configuration.REDIS_HOST, configuration.REDIS_PORT),
            timeout=REDIS_CONNECT_TIMEOUT_SECONDS,
        ):
            return True
    except OSError:
        return False


def _open_vitals_store(errors):
    for host in configuration.CASSANDRA_HOSTS:
        try:
            with socket.create_connection(
                (host, configuration.CASSANDRA_PORT),
                timeout=DB_CONNECT_TIMEOUT_SECONDS,
            ):
                break
        except OSError:
            continue
    else:
        _record_error(
            errors,
            "cassandra",
            OSError("no reachable Cassandra host"),
            "connection",
        )
        return None

    try:
        return VitalsStore(
            connect_timeout=DB_CONNECT_TIMEOUT_SECONDS,
            control_connection_timeout=DB_CONNECT_TIMEOUT_SECONDS,
        )
    except Exception as exc:
        _record_error(errors, "cassandra", exc, "connection")
        return None


def _open_mongo_store(errors):
    store = None
    try:
        store = MongoStore(
            server_selection_timeout_ms=MONGO_SERVER_SELECTION_TIMEOUT_MS
        )
        store.client.admin.command("ping")
        return store
    except Exception as exc:
        if store is not None:
            try:
                store.close()
            except Exception:
                pass
        _record_error(errors, "mongodb", exc, "connection")
        return None


def _to_float(value):
    try:
        if value is None or value == "":
            return None
        number = float(value)
        return None if math.isnan(number) else number
    except (TypeError, ValueError):
        return None


def _split_fields(value):
    if not value:
        return []
    return [item for item in str(value).split(",") if item]


def _build_analysis_doc(patientunitstayid, offset, result, values):
    missing = _split_fields(result.get("score_missing_fields"))
    invalid = _split_fields(result.get("score_invalid_fields"))

    if "temperature" in missing:
        temperature_quality = "missing"
    elif "temperature" in invalid:
        temperature_quality = "invalid"
    else:
        temperature_quality = "ok"

    return {
        "patientunitstayid": int(patientunitstayid),
        "window_start": int(offset),
        "analysis_timestamp": datetime.now(timezone.utc),
        "score_type": result.get("score_type", "UNKNOWN"),
        "mews_score": _to_float(result.get("adapted_mews_score")),
        "normalized_score": _to_float(
            result.get("normalized_risk_score")
        ),
        "mews_complete": result.get("score_complete") == "true",
        "risk_level": result.get("risk_level", "UNKNOWN"),
        "measurements": {
            "heart_rate": _to_float(values.get("heart_rate")),
            "respiratory_rate": _to_float(values.get("respiratory_rate")),
            "systolic_blood_pressure": _to_float(
                values.get("systolic_bp")
            ),
            "temperature": _to_float(values.get("temperature")),
            "oxygen_saturation": _to_float(values.get("spo2")),
        },
        "quality_indicators": {
            "available_components": int(
                result.get("score_inputs_count") or 0
            ),
            "total_physiological_components": 4,
            "missing_components": missing,
            "invalid_components": invalid,
            "temperature_quality": temperature_quality,
        },
        "explanatory_factors": [],
        "rule_version": RULE_VERSION,
        "source_dataset": "eICU-CRD",
    }


def _load_mongo_patients(store, path, only_ids, errors):
    loaded = 0

    with open(path, "r", encoding="utf-8") as file:
        for patient in csv.DictReader(file):
            patientunitstayid = patient["patientunitstayid"]

            if only_ids is not None and patientunitstayid not in only_ids:
                continue

            doc = {
                "patientunitstayid": int(patientunitstayid),
                "gender": patient.get("gender", ""),
                "age": patient.get("age", ""),
                "hospitalid": patient.get("hospitalid", ""),
                "wardid": patient.get("wardid", ""),
                "unittype": patient.get("unittype", ""),
                "apacheadmissiondx": patient.get("apacheadmissiondx", ""),
            }
            doc = {
                key: value
                for key, value in doc.items()
                if value is not None and str(value).strip() != ""
            }

            try:
                store.save_patient(doc)
                loaded += 1
            except Exception as exc:
                _record_error(
                    errors,
                    "mongodb",
                    exc,
                    f"patient {patientunitstayid}",
                )
                break

    print(f"{loaded} patients saved to MongoDB!")


def load_events(path):
    df = pd.read_csv(
        path,
        usecols=[
            configuration.CSV_ID_COLUMN,
            "offset_min",
            "hr",
            "rr",
            "spo2",
            "temp",
            "sbp",
        ],
    )
    df = df.rename(columns={
        configuration.CSV_ID_COLUMN: "patientunitstayid",
        "offset_min": "offset",
        "hr": "heart_rate",
        "rr": "respiratory_rate",
        "temp": "temperature",
        "sbp": "systolic_bp",
    })
    return df.sort_values(["offset", "patientunitstayid"]).reset_index(drop=True)


def replay(
    vitals_path=configuration.VITALS_CSV,
    speed=configuration.REPLAY_SPEED,
    max_events=None,
):

    events = load_events(vitals_path)

    if max_events is not None:
        events = events.head(max_events)

    errors = {"redis": 0, "cassandra": 0, "mongodb": 0}

    redis_ok = _redis_reachable()
    if redis_ok:
        try:
            r.ping()
        except Exception as exc:
            redis_ok = False
            _record_error(errors, "redis", exc, "connection")
    else:
        _record_error(
            errors,
            "redis",
            OSError("no reachable Redis host"),
            "connection",
        )

    vitals_store = _open_vitals_store(errors)
    mongo_store = _open_mongo_store(errors)

    if mongo_store is not None:
        try:
            mongo_store.create_indexes()
            only_ids = set(events["patientunitstayid"].astype(str))
            _load_mongo_patients(
                mongo_store,
                configuration.PATIENTS_CSV,
                only_ids,
                errors,
            )
        except Exception as exc:
            _record_error(errors, "mongodb", exc, "indexes")
            mongo_store.close()
            mongo_store = None

    previous_offset = None
    previous_alert_state = {}

    created_count = 0
    skipped_count = 0
    analysis_count = 0

    print(f"Replaying {len(events)} events...")

    try:
        for row in events.itertuples(index=False):

            offset = int(row.offset)

            if previous_offset is not None and speed > 0:
                elapsed = max(0, offset - previous_offset)
                time.sleep(elapsed * 60 / speed)

            previous_offset = offset

            patientunitstayid = str(row.patientunitstayid)

            values = {
                "temperature": row.temperature,
                "spo2": row.spo2,
                "heart_rate": row.heart_rate,
                "respiratory_rate": row.respiratory_rate,
                "systolic_bp": row.systolic_bp,
            }

            result = None
            if redis_ok:
                try:
                    update_patient_vitals(patientunitstayid, values, offset)
                    validate_measurements(patientunitstayid)
                    result = calculate_adapted_mews(patientunitstayid)
                except Exception as exc:
                    _record_error(
                        errors,
                        "redis",
                        exc,
                        f"stay {patientunitstayid} offset {offset}",
                    )

            analysis_ref = None
            if (
                mongo_store is not None
                and result is not None
                and "score_type" in result
            ):
                analysis_doc = _build_analysis_doc(
                    patientunitstayid,
                    offset,
                    result,
                    values,
                )
                try:
                    analysis_ref = mongo_store.save_analysis(analysis_doc)
                    if analysis_ref is None:
                        _record_error(
                            errors,
                            "mongodb",
                            ValueError("patient not found"),
                            f"analysis stay {patientunitstayid} "
                            f"offset {offset}",
                        )
                    else:
                        analysis_count += 1
                except Exception as exc:
                    _record_error(
                        errors,
                        "mongodb",
                        exc,
                        f"analysis stay {patientunitstayid} "
                        f"offset {offset}",
                    )

            if vitals_store is not None:
                try:
                    vitals_store.insert_measurement(
                        patientunitstayid,
                        offset,
                        hr=row.heart_rate,
                        rr=row.respiratory_rate,
                        spo2=row.spo2,
                        temp=row.temperature,
                        sbp=row.systolic_bp,
                    )
                except Exception as exc:
                    _record_error(
                        errors,
                        "cassandra",
                        exc,
                        f"stay {patientunitstayid} offset {offset}",
                    )

            if result is None or result.get("score_usable") != "true":
                continue

            level = result["risk_level"]
            score_type = result["score_type"]

            if level in ("MEDIUM", "HIGH", "CRITICAL"):

                if SEVERITY[level] > previous_alert_state.get(
                    patientunitstayid, 0
                ):

                    fingerprint = (
                        f"{patientunitstayid}|{offset}|{level}|"
                        f"{score_type}|{result['adapted_mews_score']}"
                    )

                    dedup_failed = False
                    try:
                        duplicate = r.sismember(ALERT_DEDUP_KEY, fingerprint)
                    except Exception as exc:
                        _record_error(
                            errors,
                            "redis",
                            exc,
                            f"dedup stay {patientunitstayid}",
                        )
                        duplicate = True
                        dedup_failed = True

                    if duplicate:
                        if not dedup_failed:
                            skipped_count += 1

                    else:
                        try:
                            patient_data = get_patient(patientunitstayid) or {}
                            reasons = alert_reason(patient_data)
                        except Exception as exc:
                            _record_error(
                                errors,
                                "redis",
                                exc,
                                f"alert stay {patientunitstayid} "
                                f"offset {offset}",
                            )
                            reasons = None

                        if reasons is not None:
                            event = build_event(
                                patientunitstayid,
                                offset,
                                patient_data,
                            )
                            alert_id = None
                            mongo_duplicate = False

                            if mongo_store is not None:
                                alert_id = next_alert_id()
                                if analysis_ref is None:
                                    _record_error(
                                        errors,
                                        "mongodb",
                                        ValueError(
                                            "alert skipped without analysis_ref"
                                        ),
                                        f"stay {patientunitstayid} "
                                        f"offset {offset}",
                                    )
                                else:
                                    alert_doc = build_alert_doc(
                                        alert_id,
                                        event,
                                        reasons,
                                        analysis_ref=analysis_ref,
                                        window_start=offset,
                                        rule_version=RULE_VERSION,
                                        alert_type=ALERT_TYPE,
                                    )
                                    try:
                                        saved_alert = mongo_store.create_alert(
                                            alert_doc
                                        )
                                    except Exception as exc:
                                        _record_error(
                                            errors,
                                            "mongodb",
                                            exc,
                                            f"alert stay "
                                            f"{patientunitstayid} "
                                            f"offset {offset}",
                                        )
                                    else:
                                        if (
                                            saved_alert is not None
                                            and int(saved_alert["alert_id"])
                                            != int(alert_id)
                                        ):
                                            mongo_duplicate = True

                            if mongo_duplicate:
                                skipped_count += 1
                                try:
                                    r.sadd(ALERT_DEDUP_KEY, fingerprint)
                                except Exception as exc:
                                    _record_error(
                                        errors,
                                        "redis",
                                        exc,
                                        f"dedup write stay "
                                        f"{patientunitstayid}",
                                    )
                            else:
                                try:
                                    create_alert(
                                        patientunitstayid,
                                        result["adapted_mews_score"],
                                        level,
                                        reasons,
                                        score_type,
                                        alert_id=alert_id,
                                    )
                                except Exception as exc:
                                    _record_error(
                                        errors,
                                        "redis",
                                        exc,
                                        f"alert stay {patientunitstayid} "
                                        f"offset {offset}",
                                    )
                                else:
                                    created_count += 1
                                    try:
                                        r.sadd(
                                            ALERT_DEDUP_KEY,
                                            fingerprint,
                                        )
                                    except Exception as exc:
                                        _record_error(
                                            errors,
                                            "redis",
                                            exc,
                                            f"dedup write stay "
                                            f"{patientunitstayid}",
                                        )

            if level in SEVERITY:
                previous_alert_state[patientunitstayid] = max(
                    SEVERITY[level],
                    previous_alert_state.get(patientunitstayid, 0),
                )
            else:
                previous_alert_state[patientunitstayid] = 0

    finally:
        for store in (vitals_store, mongo_store):
            if store is not None:
                try:
                    store.close()
                except Exception:
                    pass

    print("Replay finished!")
    print(f"Analyses saved: {analysis_count}")
    print(f"New alerts created: {created_count}")
    print(f"Duplicate alerts skipped: {skipped_count}")
    print(
        "Database errors: "
        f"Redis={errors['redis']}, "
        f"Cassandra={errors['cassandra']}, "
        f"MongoDB={errors['mongodb']}"
    )

    return {
        "events": len(events),
        "analyses": analysis_count,
        "created": created_count,
        "skipped": skipped_count,
        "errors": errors,
    }


def print_top_risk(number=10):

    patients = top_risk_patients(number)

    print("\n========== TOP RISK PATIENTS ==========")

    if not patients:
        print("No patients in the risk ranking.")
        return []

    for patient in patients:

        print("--------------------------------------")
        print(f"Patient ID:        {patient['patientunitstayid']}")
        print(f"Raw score:         {patient.get('adapted_mews_score', 'N/A')}")
        print(f"Normalized score:  {patient.get('normalized_risk_score', 'N/A')}")
        print(f"Risk level:        {patient.get('risk_level', 'UNKNOWN')}")
        print(f"Score type:        {patient.get('score_type', 'UNKNOWN')}")
        print(f"Ranking score:     {patient['ranking_score']:.2f}")

    print("--------------------------------------")

    return patients


def print_alerts():

    alerts = get_active_alerts()

    print("\n========== ACTIVE ALERTS ==========")

    if not alerts:
        print("No active alerts.")
        return []

    for alert in alerts:

        print("--------------------------------------")
        print(f"Alert ID:       {alert.get('alert_id', 'N/A')}")
        print(f"Patient ID:     {alert.get('patientunitstayid', 'N/A')}")
        print(f"Raw score:      {alert.get('mews', 'N/A')}")
        print(f"Risk level:     {alert.get('severity', 'N/A')}")
        print(f"Score type:     {alert.get('score_type', 'UNKNOWN')}")
        print(f"Reason:         {alert.get('reason', '')}")

    print("--------------------------------------")

    return alerts


def main():

    parser = argparse.ArgumentParser(description="HealthTwin - rejeu des mesures")

    parser.add_argument("--patients", default=configuration.PATIENTS_CSV)
    parser.add_argument("--vitals", default=configuration.VITALS_CSV)
    parser.add_argument("--speed", type=float, default=configuration.REPLAY_SPEED)
    parser.add_argument("--max-events", type=int, default=None)
    parser.add_argument("--reset", action="store_true")

    args = parser.parse_args()

    redis_ok = check_connection()
    if not redis_ok:
        print(
            "Redis unavailable: continuing with Cassandra history only.",
            file=sys.stderr,
        )

    if args.reset and redis_ok:
        try:
            reset_redis()
        except Exception as exc:
            print(f"redis reset error: {exc}", file=sys.stderr)

    ids = set(
        pd.read_csv(
            args.vitals,
            usecols=[configuration.CSV_ID_COLUMN],
        )[configuration.CSV_ID_COLUMN].astype(str)
    )

    if redis_ok:
        try:
            load_patients(args.patients, only_ids=ids)
        except Exception as exc:
            print(f"redis patient load error: {exc}", file=sys.stderr)
    else:
        print("Skipping Redis patient load.", file=sys.stderr)

    replay(args.vitals, args.speed, args.max_events)

    if redis_ok:
        try:
            print_top_risk()
        except Exception as exc:
            print(f"redis ranking error: {exc}", file=sys.stderr)

        try:
            print_alerts()
        except Exception as exc:
            print(f"redis alerts error: {exc}", file=sys.stderr)


if __name__ == "__main__":
    main()
