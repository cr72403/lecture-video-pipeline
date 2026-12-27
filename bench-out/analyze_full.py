#!/usr/bin/env python3
"""Summarize a full-core benchmark run from run-summary.json + monitor.csv."""
import csv
import json
import statistics
import sys
from pathlib import Path

out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent
summary = json.loads((out / "run-summary.json").read_text())
mon = []
for r in csv.DictReader((out / "monitor.csv").open()):
    m = {}
    for k, v in r.items():
        if k == "iso":
            m[k] = v
        elif v == "":
            m[k] = None
        else:
            m[k] = float(v) if k in ("epoch", "load1", "load5", "load15", "cpu_busy_pct", "avg_freq_mhz", "package_temp_c") else int(v)
    mon.append(m)


def f(vals):
    vals = [v for v in vals if v is not None]
    return vals


def ms(t0, t1):
    s = [m for m in mon if t0 <= m["epoch"] <= t1]
    return {
        "samples": len(s),
        "cpu_busy_avg": round(statistics.mean(f(m["cpu_busy_pct"] for m in s)), 1) if f(m["cpu_busy_pct"] for m in s) else None,
        "cpu_busy_min": round(min(f(m["cpu_busy_pct"] for m in s)), 1) if f(m["cpu_busy_pct"] for m in s) else None,
        "load1_max": round(max(f(m["load1"] for m in s)), 2) if f(m["load1"] for m in s) else None,
        "freq_avg": round(statistics.mean(f(m["avg_freq_mhz"] for m in s)), 0) if f(m["avg_freq_mhz"] for m in s) else None,
        "temp_avg": round(statistics.mean(f(m["package_temp_c"] for m in s)), 1) if f(m["package_temp_c"] for m in s) else None,
        "temp_max": round(max(f(m["package_temp_c"] for m in s)), 1) if f(m["package_temp_c"] for m in s) else None,
        "fan1_max": max(f(m["fan1_rpm"] for m in s)) if f(m["fan1_rpm"] for m in s) else None,
        "fan2_max": max(f(m["fan2_rpm"] for m in s)) if f(m["fan2_rpm"] for m in s) else None,
    }


print("== STAGES ==")
for st in summary["stages"]:
    m = ms(st["t0_epoch"], st["t1_epoch"])
    print(f"{st['stage']:12s} wall={st['wall_s']:7.2f}s xRT={st['xRT']:7.2f} effCores={st['avg_eff_cores']:5.2f} "
          f"cpuBusy={m['cpu_busy_avg']} min={m['cpu_busy_min']} loadMax={m['load1_max']} freq={m['freq_avg']} "
          f"tempAvg={m['temp_avg']} tempMax={m['temp_max']} fanMax={m['fan1_max']}/{m['fan2_max']} n={m['samples']}")

t0 = summary["start"]
t1 = summary["end"]
m = ms(t0, t1)
video = sum(e["duration_s"] for e in summary["episodes"])
print(f"\n== TOTAL == wall={t1-t0:.2f}s video={video:.2f}s xRT={video/(t1-t0):.2f} "
      f"cpuBusyAvg={m['cpu_busy_avg']} tempMax={m['temp_max']} fanMax={m['fan1_max']}/{m['fan2_max']}")

print("\n== EPISODES ==")
print("ep dur_s asrV1_wall xRT cores asrV2_wall xRT cores burnV1_wall cores burnV2_wall cores v1MB v2MB cue")
for e in summary["episodes"]:
    r = summary["results"][e["ep"]]
    def g(k):
        return r.get(k, "")
    print(f"{e['ep']} {e['duration_s']:.1f} {g('asr_v1_wall_s')} {g('asr_v1_xRT')} {g('asr_v1_eff_cores')} "
          f"{g('asr_v2_wall_s')} {g('asr_v2_xRT')} {g('asr_v2_eff_cores')} {g('burn_v1_wall_s')} {g('burn_v1_eff_cores')} "
          f"{g('burn_v2_wall_s')} {g('burn_v2_eff_cores')} {g('hard_v1_MB')} {g('hard_v2_MB')} {g('cues')}")

# stage CPU-time sums
tot_user = sum(st["cpu_user_s_sum"] + st["cpu_sys_s_sum"] for st in summary["stages"])
print(f"\nsum stage cpu-seconds (process-wide, includes parallel double-count of children? no, per-process): {tot_user:.1f}")
