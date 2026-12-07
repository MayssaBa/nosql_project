"""
Plan step 7 - history graph read from Cassandra: heart rate, SpO2 (and systolic
blood pressure when available). Timestamps are checked to be strictly increasing.

Usage:  python graph_demo.py [patient_id]
        (without id: the stay with the most heart-rate AND SpO2 readings)
"""
import sys

import matplotlib
matplotlib.use("Agg")           # save to a file, no window needed
import matplotlib.pyplot as plt

from cassandra_module import VitalsStore

with VitalsStore() as store:
    if len(sys.argv) > 1:
        pid = int(sys.argv[1])
    else:
        best, pid = -1, None
        for s in sorted(store.list_stays()):
            rows = store.get_all(s)
            score = min(sum(r["hr"] is not None for r in rows),
                        sum(r["spo2"] is not None for r in rows))
            if score > best:
                best, pid = score, s
    rows = sorted(store.get_all(pid), key=lambda r: r["offset_min"])

times = [r["ts"] for r in rows]
assert all(a < b for a, b in zip(times, times[1:])), "timestamps not increasing"
print(f"Stay {pid}: {len(rows)} measurements read from Cassandra, "
      f"{times[0]} -> {times[-1]} (timestamps strictly increasing)")


def series(key):
    return [(r["ts"], r[key]) for r in rows if r[key] is not None]


hr, sp, sbp = series("hr"), series("spo2"), series("sbp")
panels = [("Heart rate (bpm)", hr, "tab:red", "-"), ("SpO2 (%)", sp, "tab:blue", "-")]
if sbp:
    panels.append(("Systolic BP (mmHg)", sbp, "tab:green", "o"))

fig, axes = plt.subplots(len(panels), 1, sharex=True, figsize=(11, 2.8 * len(panels)))
for ax, (label, data, color, style) in zip(axes, panels):
    ax.plot([t for t, _ in data], [v for _, v in data], style, color=color,
            markersize=3, linewidth=1)
    ax.set_ylabel(label)
    ax.grid(alpha=0.3)
axes[0].set_title(f"Vital signs history from Cassandra - ICU stay {pid}")
axes[-1].set_xlabel("Simulated time")
fig.autofmt_xdate()
fig.tight_layout()

out = f"history_{pid}.png"
fig.savefig(out, dpi=150)
print("Saved", out)
