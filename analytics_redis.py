#!/usr/bin/env py -3
"""Analytics script for HealthTwin Redis prototype.

3 titled sections, each a different Redis structure and a business question,
with a short comment naming the command and the course concept.
"""

import redis
from Redis.redis_connection import r


def main():
    # 1. Sorted Set filtering: patients at HIGH risk or worse via ZRANGEBYSCORE
    print("=" * 50)
    print("1. Sorted Set filtering: patients at HIGH risk or worse")
    print("=" * 50)
    # Command: ZRANGEBYSCORE patient_risk 5 +inf
    # Course concept: Sorted Sets (ZRANGEBYSCORE, ZREVRANGE)
    high_risk = r.zrangebyscore("patient_risk", 5, "+inf")
    print(f"   Patients at HIGH risk or worse: {len(high_risk)}")
    for pid, score in high_risk[:5]:
        patient = r.hgetall(f"patient:{pid}")
        risk_level = patient.get("risk_level", "UNKNOWN")
        print(f"   - {pid}: risk_level={risk_level}, score={score:.2f}")

    # 2. Set counting: number of active alerts (SCARD active_alerts)
    #    and the count per severity (read each alert hash)
    print("\n" + "=" * 50)
    print("2. Set counting: active alerts and severity breakdown")
    print("=" * 50)
    # Command: SCARD active_alerts
    # Course concept: Sets (SCARD)
    active_count = r.scard("active_alerts")
    print(f"   Total active alerts: {active_count}")

    # Count per severity by reading each alert hash
    severity_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "NORMAL": 0}
    for alert_id in r.smembers("active_alerts"):
        alert = r.hgetall(f"alert:{alert_id}")
        if alert:
            severity = alert.get("severity", "NORMAL")
            severity_counts[severity] = severity_counts.get(severity, 0) + 1
    print(f"   Severity breakdown: {severity_counts}")

    # 3. Sorted Set ranking: top 5 via ZREVRANGE patient_risk 0 4 WITHSCORES,
    #    then HGETALL for each (heart_rate, spo2, risk_level)
    print("\n" + "=" * 50)
    print("3. Sorted Set ranking: top 5 patients by risk")
    print("=" * 50)
    # Command: ZREVRANGE patient_risk 0 4 WITHSCORES
    # Course concept: Sorted Sets (ZREVRANGE WITHSCORES)
    top5 = r.zrevrange("patient_risk", 0, 4, withscores=True)
    for pid, score in top5:
        patient = r.hgetall(f"patient:{pid}")
        heart_rate = patient.get("heart_rate", "N/A")
        spo2 = patient.get("spo2", "N/A")
        risk_level = patient.get("risk_level", "N/A")
        print(f"   - {pid}: risk_level={risk_level}, score={score:.2f}, HR={heart_rate}, SpO2={spo2}")


if __name__ == "__main__":
    main()