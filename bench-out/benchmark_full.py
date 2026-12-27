#!/usr/bin/env python3
"""Full-core Linux benchmark for lecture-video-pipeline.

Runs the same local stages as scripts/benchmark-linux.sh (audio extraction,
V1/V2 ASR, build_srt, make_final, V1/V2 hardsub burn), but schedules stages
with configurable concurrency / thread counts so the 20-core host is kept busy.

Outputs:
  - per-episode working dirs + artifacts
  - benchmark-results.csv (one row per episode)
  - stages.csv (one row per stage; throughput and effective CPU cores)
  - monitor.csv (1 s samples: load, CPU busy%, avg freq, package temp, fans)
  - run-summary.json (everything above in machine-readable form)
"""
import argparse
import concurrent.futures
import csv
import json
import os
import shutil
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

TIME_FMT = "%e %U %S %M"


def read_text(p, default=None):
    try:
        return Path(p).read_text().strip()
    except Exception:
        return default


def find_hwmon(name):
    for d in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
        if read_text(d / "name") == name:
            return d
    return None


class Monitor(threading.Thread):
    def __init__(self, out_csv, interval=1.0):
        super().__init__(daemon=True)
        self.out_csv = Path(out_csv)
        self.interval = interval
        self.stop_evt = threading.Event()
        self.coretemp = find_hwmon("coretemp")
        self.fan_hw = find_hwmon("lenovo_wmi_other")
        self.pkg_temp_file = None
        if self.coretemp:
            for lab in sorted(self.coretemp.glob("temp*_label")):
                if read_text(lab) == "Package id 0":
                    self.pkg_temp_file = self.coretemp / (lab.name.replace("_label", "_input"))
                    break
            if self.pkg_temp_file is None:
                self.pkg_temp_file = self.coretemp / "temp1_input"
        self._last_cpu = None

    def _cpu_times(self):
        line = Path("/proc/stat").read_text().splitlines()[0]
        vals = [int(x) for x in line.split()[1:]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        return sum(vals), idle

    def sample(self):
        now = time.time()
        load = read_text("/proc/loadavg", "0 0 0").split()[:3]
        cur = self._cpu_times()
        busy = None
        if self._last_cpu is not None:
            dt = cur[0] - self._last_cpu[0]
            di = cur[1] - self._last_cpu[1]
            busy = 100.0 * (dt - di) / dt if dt > 0 else 0.0
        self._last_cpu = cur
        temp = None
        if self.pkg_temp_file and self.pkg_temp_file.exists():
            try:
                temp = int(read_text(self.pkg_temp_file)) / 1000.0
            except Exception:
                pass
        fan1 = fan2 = None
        if self.fan_hw:
            for attr in ("fan1_input", "fan2_input"):
                v = read_text(self.fan_hw / attr)
                if v is not None:
                    if attr == "fan1_input":
                        fan1 = int(v)
                    else:
                        fan2 = int(v)
        freqs = []
        for p in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq")):
            v = read_text(p)
            if v:
                freqs.append(int(v) / 1000.0)
        avg_freq = statistics.mean(freqs) if freqs else None
        return {
            "epoch": round(now, 3),
            "iso": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now)),
            "load1": float(load[0]),
            "load5": float(load[1]),
            "load15": float(load[2]),
            "cpu_busy_pct": None if busy is None else round(busy, 1),
            "avg_freq_mhz": None if avg_freq is None else round(avg_freq, 0),
            "package_temp_c": temp,
            "fan1_rpm": fan1,
            "fan2_rpm": fan2,
        }

    def run(self):
        with self.out_csv.open("w", newline="") as f:
            fields = ["epoch", "iso", "load1", "load5", "load15", "cpu_busy_pct",
                      "avg_freq_mhz", "package_temp_c", "fan1_rpm", "fan2_rpm"]
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            self.sample()  # prime /proc/stat
            while not self.stop_evt.wait(self.interval):
                row = self.sample()
                w.writerow(row)
                f.flush()


class Runner:
    def __init__(self, args):
        self.a = args
        self.out = Path(args.out).resolve()
        self.skill = Path(args.skill).resolve()
        self.videos = Path(args.videos).resolve()
        self.episodes = []
        self.results = {}
        self.stages = []
        self.monitor = None

    # ---------- helpers ----------
    def parse_time_file(self, tf):
        txt = read_text(tf, "")
        parts = txt.split()
        if len(parts) < 4:
            return {"wall": None, "user": None, "sys": None, "rss_kb": None}
        try:
            return {"wall": float(parts[-4]), "user": float(parts[-3]),
                    "sys": float(parts[-2]), "rss_kb": int(parts[-1])}
        except Exception:
            return {"wall": None, "user": None, "sys": None, "rss_kb": None}

    def run_timed(self, cmd, cwd, tf, log, env=None):
        e = os.environ.copy()
        if env:
            e.update({k: str(v) for k, v in env.items()})
        full = ["/usr/bin/time", "-f", TIME_FMT, "-o", str(tf)] + [str(c) for c in cmd]
        with open(log, "wb") as lf:
            rc = subprocess.call(full, cwd=str(cwd), stdout=lf, stderr=subprocess.STDOUT, env=e)
        t = self.parse_time_file(tf)
        t["rc"] = rc
        return t

    def run_stage(self, name, items, fn, workers, note=""):
        t0_epoch = time.time()
        t0 = time.monotonic()
        if workers <= 1 or len(items) <= 1:
            out = [fn(it) for it in items]
        else:
            # LPT: start longest episodes first so the tail wave has the shortest jobs
            sched = sorted(items, key=lambda ep: -self.ep_duration(ep))
            out = []
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
                futs = [ex.submit(fn, it) for it in sched]
                for f in concurrent.futures.as_completed(futs):
                    out.append(f.result())
        wall = time.monotonic() - t0
        t1_epoch = time.time()
        # preserve input order
        order = {it: i for i, it in enumerate(items)}
        out.sort(key=lambda r: order.get(r["ep"], 0))
        cpu_s = sum((r.get("user") or 0) + (r.get("sys") or 0) for r in out)
        total_video_s = sum(self.ep_duration(r["ep"]) for r in out)
        stage = {
            "stage": name,
            "episodes": len(out),
            "workers": workers,
            "wall_s": round(wall, 3),
            "total_video_s": round(total_video_s, 3),
            "xRT": round(total_video_s / wall, 2) if wall > 0 else None,
            "cpu_user_s_sum": round(sum(r.get("user") or 0 for r in out), 2),
            "cpu_sys_s_sum": round(sum(r.get("sys") or 0 for r in out), 2),
            "avg_eff_cores": round(cpu_s / wall, 2) if wall > 0 else None,
            "t0_epoch": round(t0_epoch, 3),
            "t1_epoch": round(t1_epoch, 3),
            "note": note,
        }
        self.stages.append(stage)
        print(f"[stage] {name}: wall={wall:.2f}s video={total_video_s:.0f}s "
              f"xRT={stage['xRT']} avg_eff_cores={stage['avg_eff_cores']} workers={workers}", flush=True)
        return out, stage

    def ep_duration(self, ep):
        for e in self.episodes:
            if e["ep"] == ep:
                return e["duration_s"]
        raise KeyError(ep)

    def probe(self, path, streams=False):
        cmd = ["ffprobe", "-v", "error", "-show_entries",
               "format=duration,size" + (":stream=codec_type,codec_name,width,height,r_frame_rate" if streams else ""),
               "-of", "json", str(path)]
        return json.loads(subprocess.check_output(cmd, text=True))

    # ---------- main ----------
    def main(self):
        if self.out.exists():
            # keep env-extra.txt / script if present; clean prior artifacts only
            for p in list(self.out.glob("p[0-9][0-9]")):
                shutil.rmtree(p, ignore_errors=True)
        self.out.mkdir(parents=True, exist_ok=True)

        # discover episodes
        for mp4 in sorted(self.videos.glob("p[0-9][0-9].mp4")):
            ep = mp4.stem
            j = self.probe(mp4, streams=True)
            v = [s for s in j["streams"] if s["codec_type"] == "video"][0]
            a = [s for s in j["streams"] if s["codec_type"] == "audio"][0]
            self.episodes.append({
                "ep": ep, "file": mp4.name, "path": str(mp4),
                "duration_s": float(j["format"]["duration"]),
                "size_bytes": int(j["format"]["size"]),
                "width": v["width"], "height": v["height"],
                "fps": v["r_frame_rate"], "vcodec": v["codec_name"], "acodec": a["codec_name"],
                "workdir": str(self.out / ep),
            })
        if not self.episodes:
            raise SystemExit(f"no pNN.mp4 found in {self.videos}")
        for e in self.episodes:
            wd = Path(e["workdir"])
            wd.mkdir(parents=True, exist_ok=True)
            link = wd / "input.mp4"
            if not link.exists():
                link.symlink_to(e["path"])
            self.results[e["ep"]] = {"ep": e["ep"], "duration_s": e["duration_s"]}

        # env.txt
        gov = read_text("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor", "?")
        env_txt = f"""date={time.strftime('%Y-%m-%dT%H:%M:%S%z')}
host={os.uname().nodename}
uname={' '.join(os.uname())}
cpu={read_text('/proc/cpuinfo').split('model name')[1].split(':')[1].strip() if 'model name' in read_text('/proc/cpuinfo') else '?'}
nproc={os.cpu_count()}
mem={int(read_text('/proc/meminfo').split('MemTotal:')[1].split()[0])/1048576:.1f} GiB
node={subprocess.check_output(['node', '-v'], text=True).strip()}
npm={subprocess.check_output(['npm', '-v'], text=True).strip()}
ffmpeg={subprocess.check_output(['ffmpeg', '-version'], text=True).splitlines()[0]}
governor={gov}
V1_THREADS={self.a.v1_threads}
V1_WORKERS={self.a.v1_workers}
V2_THREADS={self.a.v2_threads}
V2_WORKERS={self.a.v2_workers}
BURN_WORKERS={self.a.burn_workers}
MODE=full-core parallel benchmark
"""
        (self.out / "env.txt").write_text(env_txt)

        self.monitor = Monitor(self.out / "monitor.csv", interval=1.0)
        self.monitor.start()

        # 1) audio extraction (sequential; tiny)
        def audio_job(ep):
            wd = Path(self.out / ep)
            t = self.run_timed(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", "input.mp4",
                 "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "audio16k.wav"],
                wd, wd / "t_audio.txt", wd / "audio.log")
            if t["rc"] != 0:
                raise RuntimeError(f"audio failed {ep}")
            self.results[ep].update({"audio_wall_s": t["wall"], "audio_user_s": t["user"], "audio_sys_s": t["sys"]})
            return {"ep": ep, **t}
        self.run_stage("audio_extract", [e["ep"] for e in self.episodes], audio_job, 1,
                       "sequential; ffmpeg 16k mono pcm_s16le")

        # 2) ASR V1
        def asr_job(ep, label, threads):
            wd = Path(self.out / ep)
            t = self.run_timed(["node", str(self.skill / "scripts/transcribe.mjs")],
                               wd, wd / f"t_asr_{label}.txt", wd / f"asr_{label}.log",
                               env={"THREADS": threads})
            if t["rc"] != 0 or not (wd / "segments.json").exists():
                raise RuntimeError(f"asr {label} failed {ep} rc={t['rc']}")
            shutil.copyfile(wd / "segments.json", wd / f"segments_{label}.json")
            r = self.results[ep]
            r[f"asr_{label}_wall_s"] = t["wall"]
            r[f"asr_{label}_user_s"] = t["user"]
            r[f"asr_{label}_sys_s"] = t["sys"]
            r[f"asr_{label}_eff_cores"] = round(((t["user"] or 0) + (t["sys"] or 0)) / t["wall"], 2) if t["wall"] else None
            r[f"asr_{label}_xRT"] = round(self.ep_duration(ep) / t["wall"], 1) if t["wall"] else None
            return {"ep": ep, **t}
        _, st = self.run_stage("asr_v1", [e["ep"] for e in self.episodes],
                               lambda ep: asr_job(ep, "v1", self.a.v1_threads),
                               self.a.v1_workers, f"THREADS={self.a.v1_threads}, workers={self.a.v1_workers}")
        self.stages[-1]["threads"] = self.a.v1_threads

        # 3) ASR V2
        _, st = self.run_stage("asr_v2", [e["ep"] for e in self.episodes],
                               lambda ep: asr_job(ep, "v2", self.a.v2_threads),
                               self.a.v2_workers, f"THREADS={self.a.v2_threads}, workers={self.a.v2_workers}")
        self.stages[-1]["threads"] = self.a.v2_threads

        # 4) build_srt (from V2 segments.json)
        def build_job(ep):
            wd = Path(self.out / ep)
            t = self.run_timed(["node", str(self.skill / "scripts/build_srt.mjs")],
                               wd, wd / "t_build.txt", wd / "build.log")
            if t["rc"] != 0 or not (wd / "cues.json").exists():
                raise RuntimeError(f"build_srt failed {ep}")
            cues = len(json.loads((wd / "cues.json").read_text()))
            self.results[ep].update({"build_wall_s": t["wall"], "cues": cues})
            return {"ep": ep, **t}
        self.run_stage("build_srt", [e["ep"] for e in self.episodes], build_job, 1, "sequential")

        # 5) chunks/fixed + make_final -> .ass
        chunk_js = r'''
const fs=require("fs"); const cues=JSON.parse(fs.readFileSync("cues.json","utf8")); const PER=200;
fs.mkdirSync("chunks",{recursive:true}); fs.mkdirSync("fixed",{recursive:true});
let n=0; for(let i=0;i<cues.length;i+=PER){ n++;
  const body=cues.slice(i,i+PER).map((c,j)=>`${i+j+1}|${c.text}`).join("\n")+"\n";
  fs.writeFileSync(`chunks/chunk${n}.txt`,body); fs.writeFileSync(`fixed/chunk${n}.txt`,body);
}
console.log("cues",cues.length,"chunks",n);
'''

        def prep_job(ep):
            wd = Path(self.out / ep)
            t = self.run_timed(["node", "-e", chunk_js], wd, wd / "t_chunks.txt", wd / "chunks.log")
            if t["rc"] != 0:
                raise RuntimeError(f"chunks failed {ep}")
            t2 = self.run_timed(["node", str(self.skill / "scripts/make_final.mjs"), ep, ep],
                                wd, wd / "t_make_final.txt", wd / "make.log")
            if t2["rc"] != 0 or not (wd / f"{ep}.ass").exists():
                raise RuntimeError(f"make_final failed {ep}")
            self.results[ep].update({"prep_ass_wall_s": round(t["wall"] + t2["wall"], 3)})
            return {"ep": ep, **t2}
        self.run_stage("prep_ass", [e["ep"] for e in self.episodes], prep_job, 1,
                       "chunks+fixed copy + make_final.mjs -> .ass")

        # 6/7) burn V1 / V2
        def burn_job(ep, label):
            wd = Path(self.out / ep)
            outname = f"{ep}_硬字幕_{label}.mp4"
            cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", "input.mp4",
                   "-vf", f"ass={ep}.ass", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21"]
            if label == "v1":
                cmd += ["-c:a", "aac", "-b:a", "160k"]
            else:
                cmd += ["-c:a", "copy"]
            cmd += ["-movflags", "+faststart", outname]
            t = self.run_timed(cmd, wd, wd / f"t_burn_{label}.txt", wd / f"burn_{label}.log")
            outp = wd / outname
            if t["rc"] != 0 or not outp.exists():
                raise RuntimeError(f"burn {label} failed {ep} rc={t['rc']}")
            j = self.probe(outp, streams=True)
            v = [s for s in j["streams"] if s["codec_type"] == "video"][0]
            a = [s for s in j["streams"] if s["codec_type"] == "audio"][0]
            r = self.results[ep]
            r[f"burn_{label}_wall_s"] = t["wall"]
            r[f"burn_{label}_user_s"] = t["user"]
            r[f"burn_{label}_sys_s"] = t["sys"]
            r[f"burn_{label}_eff_cores"] = round(((t["user"] or 0) + (t["sys"] or 0)) / t["wall"], 2) if t["wall"] else None
            r[f"hard_{label}_MB"] = round(outp.stat().st_size / 1048576, 2)
            r[f"hard_audio_{label}"] = a["codec_name"]
            abr = str(a.get("bit_rate", ""))
            r[f"hard_audio_kbps_{label}"] = round(int(abr) / 1000) if abr.isdigit() else None
            r[f"hard_{label}_vcodec"] = v["codec_name"]
            r[f"hard_{label}_duration_s"] = float(j["format"]["duration"])
            return {"ep": ep, **t}
        for label in ("v1", "v2"):
            self.run_stage(f"burn_{label}", [e["ep"] for e in self.episodes],
                           lambda ep, l=label: burn_job(ep, l), self.a.burn_workers,
                           f"{self.a.burn_workers} concurrent ffmpeg; libx264 veryfast crf21; audio=" +
                           ("aac 160k" if label == "v1" else "copy"))

        # stop monitor
        self.monitor.stop_evt.set()
        self.monitor.join(timeout=5)

        # write CSV
        fields = ["episode", "duration_s", "audio_wall_s", "audio_user_s", "audio_sys_s",
                  "asr_v1_wall_s", "asr_v1_user_s", "asr_v1_sys_s", "asr_v1_xRT", "asr_v1_eff_cores",
                  "asr_v2_wall_s", "asr_v2_user_s", "asr_v2_sys_s", "asr_v2_xRT", "asr_v2_eff_cores",
                  "build_wall_s", "prep_ass_wall_s",
                  "burn_v1_wall_s", "burn_v1_user_s", "burn_v1_sys_s", "burn_v1_eff_cores",
                  "burn_v2_wall_s", "burn_v2_user_s", "burn_v2_sys_s", "burn_v2_eff_cores",
                  "hard_v1_MB", "hard_v2_MB", "hard_audio_v1", "hard_audio_v2",
                  "hard_audio_kbps_v1", "hard_audio_kbps_v2", "cues", "note"]
        with (self.out / "benchmark-results.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            for e in self.episodes:
                r = self.results[e["ep"]]
                r["episode"] = e["ep"]
                r["note"] = "OK"
                w.writerow(r)

        # stages.csv
        sfields = ["stage", "episodes", "threads", "workers", "wall_s", "total_video_s", "xRT",
                   "cpu_user_s_sum", "cpu_sys_s_sum", "avg_eff_cores", "t0_epoch", "t1_epoch", "note"]
        with (self.out / "stages.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=sfields, extrasaction="ignore")
            w.writeheader()
            for s in self.stages:
                w.writerow(s)

        summary = {
            "args": vars(self.a),
            "episodes": self.episodes,
            "results": self.results,
            "stages": self.stages,
            "start": self.stages[0]["t0_epoch"] if self.stages else None,
            "end": self.stages[-1]["t1_epoch"] if self.stages else None,
        }
        (self.out / "run-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
        total_wall = (self.stages[-1]["t1_epoch"] - self.stages[0]["t0_epoch"]) if self.stages else 0
        total_video = sum(e["duration_s"] for e in self.episodes)
        print(f"ALL DONE: total_stage_wall={total_wall:.1f}s total_video={total_video:.1f}s "
              f"overall_xRT={total_video/total_wall:.1f}x", flush=True)


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--videos", required=True)
    p.add_argument("--skill", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--v1-threads", type=int, default=10)
    p.add_argument("--v1-workers", type=int, default=1)
    p.add_argument("--v2-threads", type=int, default=4)
    p.add_argument("--v2-workers", type=int, default=1)
    p.add_argument("--burn-workers", type=int, default=3)
    return p.parse_args()


if __name__ == "__main__":
    Runner(parse_args()).main()
