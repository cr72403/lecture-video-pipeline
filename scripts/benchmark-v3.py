#!/usr/bin/env python3
"""benchmark-v3.py — 跨平台（macOS / Linux）ASR + 硬字幕烧录优化与公平基准工具。

纯 Python 标准库，无第三方依赖。子进程统一用 Popen + os.wait4 计时，
记录每个任务的 wall/user/sys/maxrss、阶段吞吐与资源采样。

子命令：
  env          记录环境、输入/模型 SHA256 -> <out>/<platform>/env.json
  asr-pilot    单进程 THREADS 扫描 + 4 短集批量 workers 扫描
  burn-pilot   60s 片段上的 workers × threads × tune 矩阵（可做重复/音频策略）
  asr-full     完整集数按指定 workers/threads 跑 N 次
  burn-full    完整集数按指定 workers/threads/tune/audio 跑 N 次
  report       根据已有 CSV 生成 report-auto.md

示例：
  python3 scripts/benchmark-v3.py env --videos ~/videos/gaoshu-v1
  python3 scripts/benchmark-v3.py asr-pilot --videos ~/videos/gaoshu-v1
  python3 scripts/benchmark-v3.py burn-pilot --videos ~/videos/gaoshu-v1 --ass-dir ~/bench-out
  python3 scripts/benchmark-v3.py asr-full --videos ~/videos/gaoshu-v1 --workers 3 --threads 4 --repeats 2 --label best
  python3 scripts/benchmark-v3.py burn-full --videos ~/videos/gaoshu-v1 --ass-dir ~/bench-out \
      --workers 4 --threads 4 --tune off --audio copy --repeats 2 --label best
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUT = REPO_DIR / "bench-v3"
ASR_THREADS_DEFAULT = 4

MONITOR_FIELDS = [
    "stage", "ts", "elapsed_s", "load1", "load5", "load15",
    "cpu_busy_pct", "avg_freq_mhz", "package_temp_c", "max_temp_c",
    "fan1_rpm", "fan2_rpm",
]


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def plat_name() -> str:
    s = platform.system().lower()
    if s == "darwin":
        return "macos"
    if s == "linux":
        return "linux"
    return s or "unknown"


def rel_or_abs(p: Path) -> str:
    """仓库内路径用相对路径记录，其余用绝对路径。"""
    try:
        return str(p.resolve().relative_to(REPO_DIR.resolve()))
    except Exception:
        return str(p)


def sanitize_name(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", s)


def parse_csv_arg(value: str, cast=str) -> list:
    out = []
    for part in str(value).split(","):
        part = part.strip()
        if part:
            out.append(cast(part))
    return out


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run_capture(cmd: list[str], timeout: float = 30.0) -> tuple[int, str, str]:
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except Exception as e:  # noqa: BLE001
        return -1, "", str(e)


def resolve_bin(value: str) -> str:
    if os.path.sep in value:
        p = Path(value).expanduser()
        if p.exists():
            return str(p.resolve())
        raise SystemExit(f"找不到可执行文件: {value}")
    found = shutil.which(value)
    if not found:
        raise SystemExit(f"PATH 中找不到命令: {value}")
    return found


def iso_now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def natural_key(name: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


# ---------------------------------------------------------------------------
# 命令日志 / CSV / 配置
# ---------------------------------------------------------------------------
class Context:
    def __init__(self, args):
        self.args = args
        self.platform = plat_name()
        base = Path(args.out).expanduser() if args.out else DEFAULT_OUT
        self.out_root = (base / self.platform).resolve()
        self.out_root.mkdir(parents=True, exist_ok=True)
        self.commands_log = self.out_root / "commands.log"
        self.monitor_csv = self.out_root / "monitor.csv"
        self.skill_dir = Path(args.skill_dir).expanduser().resolve() if args.skill_dir else (REPO_DIR / "skill")
        self.ffmpeg = resolve_bin(args.ffmpeg or "ffmpeg")
        self.ffprobe = resolve_bin(args.ffprobe or "ffprobe")
        self.node = resolve_bin(args.node or "node")
        self.monitor_interval = float(args.monitor_interval or 1.0)
        self.videos_dir = Path(args.videos).expanduser().resolve() if getattr(args, "videos", None) else None
        self.ass_dir = Path(args.ass_dir).expanduser().resolve() if getattr(args, "ass_dir", None) else None

    def log_command(self, cmd, cwd=None):
        line = cmd if isinstance(cmd, str) else " ".join(
            shlex_quote(str(c)) for c in cmd
        )
        extra = f"  (cwd={cwd})" if cwd else ""
        with open(self.commands_log, "a", encoding="utf-8") as f:
            f.write(f"[{iso_now()}] {line}{extra}\n")

    def videos(self) -> list[Path]:
        if not self.videos_dir or not self.videos_dir.is_dir():
            raise SystemExit("--videos 必须是包含 mp4 的目录")
        vids = sorted(
            [p for p in self.videos_dir.iterdir() if p.is_file() and p.suffix.lower() == ".mp4"],
            key=lambda p: natural_key(p.stem),
        )
        if not vids:
            raise SystemExit(f"视频目录里没有 mp4: {self.videos_dir}")
        return vids

    def video_map(self) -> dict[str, Path]:
        return {p.stem: p for p in self.videos()}

    def find_ass(self, ep: str) -> Path:
        if not self.ass_dir or not self.ass_dir.is_dir():
            raise SystemExit("烧录命令需要 --ass-dir（含 <集名>.ass 或 <集名>/<集名>.ass）")
        for cand in (self.ass_dir / f"{ep}.ass", self.ass_dir / ep / f"{ep}.ass"):
            if cand.is_file():
                return cand.resolve()
        raise SystemExit(f"找不到 {ep}.ass（检查 --ass-dir: {self.ass_dir}）")

    def find_skill_script(self, name: str) -> Path:
        p = self.skill_dir / "scripts" / name
        if not p.is_file():
            raise SystemExit(f"找不到 {p}（检查 --skill-dir）")
        return p

    def base_env(self, extra: dict | None = None) -> dict:
        env = os.environ.copy()
        if extra:
            env.update({k: str(v) for k, v in extra.items()})
        return env


def shlex_quote(s: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_@%+=:,./-]+", s):
        return s
    return "'" + s.replace("'", "'\"'\"'") + "'"


def write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        fieldnames = list(rows[0].keys()) if rows else []
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fnum(v, default=None):
    try:
        if v == "" or v is None:
            return default
        return float(v)
    except Exception:
        return default


# ---------------------------------------------------------------------------
# 资源监控
# ---------------------------------------------------------------------------
class LinuxCpuTimes:
    def __init__(self):
        self.prev_busy = None
        self.prev_total = None

    def busy_pct(self):
        try:
            with open("/proc/stat", "r", encoding="utf-8") as f:
                line = f.readline()
        except OSError:
            return None
        parts = line.split()
        if not parts or parts[0] != "cpu":
            return None
        vals = [int(x) for x in parts[1:]]
        # user nice system idle iowait irq softirq steal guest guest_nice
        while len(vals) < 8:
            vals.append(0)
        idle = vals[3] + vals[4]
        total = sum(vals[:8])
        busy = total - idle
        if self.prev_total is None:
            self.prev_total, self.prev_busy = total, busy
            return None
        dt = total - self.prev_total
        db = busy - self.prev_busy
        self.prev_total, self.prev_busy = total, busy
        if dt <= 0:
            return None
        return round(max(0.0, min(100.0, 100.0 * db / dt)), 1)


def linux_avg_freq_mhz():
    vals = []
    for p in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq"):
        try:
            vals.append(int(p.read_text().strip()) / 1000.0)
        except Exception:
            pass
    return round(sum(vals) / len(vals), 0) if vals else None


def linux_sensors():
    pkg_temp = None
    max_temp = None
    fans = []
    for hw in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
        try:
            name = (hw / "name").read_text().strip()
        except Exception:
            name = ""
        for tin in hw.glob("temp*_input"):
            try:
                t = int(tin.read_text().strip()) / 1000.0
            except Exception:
                continue
            if -20 <= t <= 150:
                max_temp = t if max_temp is None else max(max_temp, t)
                label = ""
                lp = tin.with_name(tin.name.replace("_input", "_label"))
                if lp.exists():
                    label = lp.read_text().strip()
                if name in ("coretemp", "zenpower", "k10temp") and (
                    "Package" in label or "Tdie" in label or "Tctl" in label
                ):
                    pkg_temp = t
                elif pkg_temp is None and name in ("coretemp", "zenpower", "k10temp") and label in ("", "Package id 0"):
                    pkg_temp = t
        for fin in hw.glob("fan*_input"):
            try:
                rpm = int(fin.read_text().strip())
                if rpm > 0:
                    fans.append(rpm)
            except Exception:
                pass
    fans = sorted(fans, reverse=True)
    return pkg_temp, max_temp, (fans[0] if len(fans) > 0 else None), (fans[1] if len(fans) > 1 else None)


class Monitor:
    """后台采样线程。Linux 只读 /proc 与 /sys，不 fork 子进程，避免干扰 os.wait4(-1)。"""

    def __init__(self, ctx: Context):
        self.ctx = ctx
        self.interval = ctx.monitor_interval
        self._stop = threading.Event()
        self._thread = None
        self._stage = None
        self._t0 = None
        self._cpu = LinuxCpuTimes()
        self._lock = threading.Lock()
        self._ensure_header()

    def _ensure_header(self):
        p = self.ctx.monitor_csv
        if not p.exists() or p.stat().st_size == 0:
            with open(p, "w", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=MONITOR_FIELDS).writeheader()

    def _sample(self):
        try:
            l1, l5, l15 = os.getloadavg()
        except Exception:
            l1 = l5 = l15 = None
        busy = self._cpu.busy_pct() if plat_name() == "linux" else None
        freq = linux_avg_freq_mhz() if plat_name() == "linux" else None
        pkg_t = max_t = fan1 = fan2 = None
        if plat_name() == "linux":
            pkg_t, max_t, fan1, fan2 = linux_sensors()
        return {
            "stage": self._stage,
            "ts": iso_now(),
            "elapsed_s": round(time.monotonic() - self._t0, 2),
            "load1": None if l1 is None else round(l1, 2),
            "load5": None if l5 is None else round(l5, 2),
            "load15": None if l15 is None else round(l15, 2),
            "cpu_busy_pct": busy,
            "avg_freq_mhz": freq,
            "package_temp_c": pkg_t,
            "max_temp_c": max_t,
            "fan1_rpm": fan1,
            "fan2_rpm": fan2,
        }

    def _run(self):
        while not self._stop.is_set():
            row = self._sample()
            with self._lock:
                with open(self.ctx.monitor_csv, "a", newline="", encoding="utf-8") as f:
                    csv.DictWriter(f, fieldnames=MONITOR_FIELDS).writerow(row)
            self._stop.wait(self.interval)

    def start(self, stage: str):
        self._stage = stage
        self._t0 = time.monotonic()
        self._cpu = LinuxCpuTimes()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="monitor", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=max(2.0, self.interval * 2))
            self._thread = None

    def summary(self, stage: str | None = None) -> dict:
        stage = stage or self._stage
        if not self.ctx.monitor_csv.exists():
            return {}
        rows = [r for r in read_csv(self.ctx.monitor_csv) if r.get("stage") == stage]
        if not rows:
            return {}
        def vals(k):
            return [fnum(r.get(k)) for r in rows if fnum(r.get(k)) is not None]
        out = {"samples": len(rows)}
        for key, stat in (
            ("load1", "max"), ("load5", "max"), ("cpu_busy_pct", "avg"),
            ("cpu_busy_pct", "max"), ("avg_freq_mhz", "avg"), ("avg_freq_mhz", "max"),
            ("package_temp_c", "avg"), ("package_temp_c", "max"),
            ("max_temp_c", "max"), ("fan1_rpm", "max"), ("fan2_rpm", "max"),
        ):
            v = vals(key)
            if not v:
                continue
            name = {
                ("load1", "max"): "peak_load1",
                ("load5", "max"): "peak_load5",
                ("cpu_busy_pct", "avg"): "avg_busy_pct",
                ("cpu_busy_pct", "max"): "max_busy_pct",
                ("avg_freq_mhz", "avg"): "avg_freq_mhz",
                ("avg_freq_mhz", "max"): "max_freq_mhz",
                ("package_temp_c", "avg"): "avg_pkg_temp_c",
                ("package_temp_c", "max"): "max_pkg_temp_c",
                ("max_temp_c", "max"): "max_temp_c",
                ("fan1_rpm", "max"): "max_fan1_rpm",
                ("fan2_rpm", "max"): "max_fan2_rpm",
            }[(key, stat)]
            out[name] = round(statistics.mean(v), 1) if stat == "avg" else round(max(v), 1)
        return out


# ---------------------------------------------------------------------------
# 子进程计时：Popen + os.wait4
# ---------------------------------------------------------------------------
def _log_tail(path: Path, n: int = 12) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return " | ".join(lines[-n:])[:500]
    except Exception:
        return ""


def run_pool(ctx: Context, jobs: list[dict], max_workers: int = 1,
             stage: str | None = None) -> dict:
    """并发启动最多 max_workers 个作业，通过 os.wait4(-1, 0) 回收。

    每个 job: {name, cmd, cwd, env(optional), log_path}
    返回 {stage_wall, jobs: [{name, wall_s, user_s, sys_s, maxrss_kb, rc, log_path, cmd, error}]}
    """
    queue = list(jobs)
    pending: dict[int, dict] = {}
    results: list[dict] = []
    stage_start = None
    stage_end = None

    def launch(job):
        nonlocal stage_start
        cwd = str(job["cwd"])
        log_path = Path(job["log_path"])
        log_path.parent.mkdir(parents=True, exist_ok=True)
        env = job.get("env") or ctx.base_env()
        ctx.log_command(job["cmd"], cwd=cwd)
        t_launch = time.monotonic()
        if stage_start is None:
            stage_start = t_launch
        logf = open(log_path, "wb")
        try:
            proc = subprocess.Popen(
                [str(c) for c in job["cmd"]], cwd=cwd, env=env,
                stdout=logf, stderr=subprocess.STDOUT,
            )
        except Exception as e:  # noqa: BLE001
            logf.close()
            results.append({
                "name": job["name"], "wall_s": round(time.monotonic() - t_launch, 3),
                "user_s": 0.0, "sys_s": 0.0, "maxrss_kb": 0, "rc": -999,
                "log_path": str(log_path), "cmd": job["cmd"], "error": str(e),
            })
            return
        pending[proc.pid] = {
            "job": job, "proc": proc, "logf": logf,
            "t_launch": t_launch, "log_path": log_path,
        }

    try:
        while queue or pending:
            while queue and len(pending) < max(1, max_workers):
                launch(queue.pop(0))
            if not pending:
                break
            pid, status, ru = os.wait4(-1, 0)
            t_end = time.monotonic()
            info = pending.pop(pid, None)
            if info is None:
                # 理论上不会发生（监控线程不 fork 子进程）
                continue
            proc = info["proc"]
            proc.returncode = os.waitstatus_to_exitcode(status)
            try:
                info["logf"].close()
            except Exception:
                pass
            maxrss = ru.ru_maxrss
            if platform.system() == "Darwin":
                maxrss = maxrss / 1024.0  # macOS 是字节 -> KiB
            results.append({
                "name": info["job"]["name"],
                "wall_s": round(t_end - info["t_launch"], 3),
                "user_s": round(ru.ru_utime, 3),
                "sys_s": round(ru.ru_stime, 3),
                "maxrss_kb": int(round(maxrss)),
                "rc": proc.returncode,
                "log_path": str(info["log_path"]),
                "cmd": info["job"]["cmd"],
                "error": "",
            })
            stage_end = t_end
    except BaseException:
        # 中断时清理仍存活的子进程
        for info in pending.values():
            try:
                info["proc"].kill()
            except Exception:
                pass
            try:
                os.wait4(info["proc"].pid, 0)
                info["proc"].returncode = -9
            except Exception:
                pass
            try:
                info["logf"].close()
            except Exception:
                pass
        raise

    stage_wall = round((stage_end - stage_start), 3) if stage_start and stage_end else 0.0
    if stage:
        ctx.log_command(f"# stage {stage} wall={stage_wall}s")
    return {"stage_wall": stage_wall, "jobs": results}


# ---------------------------------------------------------------------------
# 视频 / 音频 / 字幕辅助
# ---------------------------------------------------------------------------
def video_duration(ctx: Context, video: Path) -> float:
    rc, out, _ = run_capture([
        ctx.ffprobe, "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video),
    ])
    try:
        return round(float(out.strip()), 3)
    except Exception:
        return 0.0


def probe_media(ctx: Context, path: Path) -> dict:
    rc, out, err = run_capture([
        ctx.ffprobe, "-v", "error", "-show_entries",
        "format=duration,size:stream=codec_type,codec_name",
        "-of", "json", str(path),
    ])
    info = {"duration_s": None, "vcodec": None, "acodec": None, "size_bytes": None, "error": ""}
    if rc != 0:
        info["error"] = err.strip()[:200]
        return info
    try:
        d = json.loads(out)
        info["duration_s"] = round(float(d.get("format", {}).get("duration", 0)), 3)
        info["size_bytes"] = int(d.get("format", {}).get("size", 0))
        for st in d.get("streams", []):
            if st.get("codec_type") == "video" and info["vcodec"] is None:
                info["vcodec"] = st.get("codec_name")
            if st.get("codec_type") == "audio" and info["acodec"] is None:
                info["acodec"] = st.get("codec_name")
    except Exception as e:  # noqa: BLE001
        info["error"] = str(e)
    return info


def ensure_audio(ctx: Context, video: Path, cache_dir: Path) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    wav = cache_dir / f"{video.stem}.wav"
    if wav.exists() and wav.stat().st_size > 1024:
        return wav
    tmp = cache_dir / f".{video.stem}.tmp.wav"
    cmd = [ctx.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(video),
           "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(tmp)]
    ctx.log_command(cmd, cwd=cache_dir)
    p = subprocess.run(cmd, cwd=str(cache_dir), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        raise SystemExit(f"抽取音频失败 {video.name}: {p.stderr[:300]}")
    tmp.replace(wav)
    return wav


def segments_info(segments_path: Path) -> dict:
    if not segments_path.exists():
        return {"ok": False, "segments": 0, "text_chars": 0, "text_sha": "", "error": "segments.json 不存在"}
    try:
        data = json.loads(segments_path.read_text(encoding="utf-8"))
        texts = [str(s.get("text", "")).strip() for s in data]
        joined = "\n".join(texts)
        return {
            "ok": True, "segments": len(data),
            "text_chars": len(joined),
            "text_sha": hashlib.sha256(joined.encode("utf-8")).hexdigest()[:16],
            "speech_s": round(sum(max(0.0, float(s.get("end", 0)) - float(s.get("start", 0))) for s in data), 2),
            "error": "",
        }
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "segments": 0, "text_chars": 0, "text_sha": "", "error": str(e)}


def aggregate_records(records: list[dict], stage_wall: float, details: dict) -> dict:
    """把一组 job 计时汇总为一行。"""
    ok = all(r["rc"] == 0 for r in records) and bool(records)
    wall = stage_wall if stage_wall > 0 else max((r["wall_s"] for r in records), default=0.0)
    user = sum(r["user_s"] for r in records if r["rc"] == 0)
    sys_ = sum(r["sys_s"] for r in records if r["rc"] == 0)
    cpu = user + sys_
    return {
        "ok": ok,
        "wall_s": round(wall, 3),
        "user_s": round(user, 3),
        "sys_s": round(sys_, 3),
        "cpu_s": round(cpu, 3),
        "maxrss_kb": max((r["maxrss_kb"] for r in records), default=0),
        "effective_cores": round(cpu / wall, 2) if wall > 0 else 0.0,
        "job_walls": ";".join(f"{r['name']}:{r['wall_s']}" for r in records),
        "job_rcs": ";".join(f"{r['name']}:{r['rc']}" for r in records),
        "details": details,
    }


# ---------------------------------------------------------------------------
# env
# ---------------------------------------------------------------------------
def cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except Exception:
        pass
    if platform.system() == "Darwin":
        rc, out, _ = run_capture(["sysctl", "-n", "machdep.cpu.brand_string"])
        if rc == 0:
            return out.strip()
    return platform.processor() or platform.machine()


def physical_cores() -> int:
    if platform.system() == "Darwin":
        rc, out, _ = run_capture(["sysctl", "-n", "hw.physicalcpu"])
        if rc == 0:
            try:
                return int(out.strip())
            except Exception:
                pass
    try:
        pairs = set()
        phys_id = core_id = None
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                if phys_id is not None and core_id is not None:
                    pairs.add((phys_id, core_id))
                phys_id = core_id = None
                continue
            if line.startswith("physical id"):
                phys_id = line.split(":", 1)[1].strip()
            elif line.startswith("core id"):
                core_id = line.split(":", 1)[1].strip()
        if phys_id is not None and core_id is not None:
            pairs.add((phys_id, core_id))
        if pairs:
            return len(pairs)
    except Exception:
        pass
    return os.cpu_count() or 0


def mem_total_bytes() -> int | None:
    try:
        if platform.system() == "Linux":
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
        elif platform.system() == "Darwin":
            rc, out, _ = run_capture(["sysctl", "-n", "hw.memsize"])
            if rc == 0:
                return int(out.strip())
    except Exception:
        pass
    return None


def read_text_quiet(p: str | Path) -> str | None:
    try:
        return Path(p).read_text().strip()
    except Exception:
        return None


def find_model_dir(skill_dir: Path) -> Path | None:
    cands = []
    if os.environ.get("SENSEVOICE_MODEL_DIR"):
        cands.append(Path(os.environ["SENSEVOICE_MODEL_DIR"]))
    cands += [
        skill_dir / "models",
        Path.home() / ".dsh" / "speech-to-text" / "sensevoice" / "models",
        Path.home() / ".dsh-web" / "speech-to-text" / "sensevoice" / "models",
    ]
    for d in cands:
        if (d / "sensevoice-onnx" / "model.int8.onnx").is_file() and (d / "silero" / "silero_vad.onnx").is_file():
            return d.resolve()
    return None


def cmd_env(ctx: Context):
    env = ctx.base_env()
    rc_n, node_v, _ = run_capture([ctx.node, "-v"])
    rc_f, ff_v, _ = run_capture([ctx.ffmpeg, "-version"])
    rc_p, fp_v, _ = run_capture([ctx.ffprobe, "-version"])
    model_dir = find_model_dir(ctx.skill_dir)
    models = {}
    if model_dir:
        for rel in ("sensevoice-onnx/model.int8.onnx", "sensevoice-onnx/tokens.txt", "silero/silero_vad.onnx"):
            p = model_dir / rel
            models[rel] = {"path": str(p), "bytes": p.stat().st_size if p.exists() else None,
                           "sha256": sha256_file(p) if p.exists() else None}
    videos = []
    for p in ctx.videos():
        videos.append({
            "name": p.name, "path": str(p), "bytes": p.stat().st_size,
            "duration_s": video_duration(ctx, p), "sha256": sha256_file(p),
        })
    # 软件包版本
    sherpa_pkg = ctx.skill_dir / "node_modules" / "sherpa-onnx-node" / "package.json"
    sherpa_version = None
    if sherpa_pkg.exists():
        try:
            sherpa_version = json.loads(sherpa_pkg.read_text()).get("version")
        except Exception:
            pass
    governors = {}
    for p in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_governor")):
        v = read_text_quiet(p)
        if v:
            governors[v] = governors.get(v, 0) + 1
    epp = {}
    for p in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/energy_performance_preference")):
        v = read_text_quiet(p)
        if v:
            epp[v] = epp.get(v, 0) + 1
    power_supply = {}
    for p in sorted(Path("/sys/class/power_supply").glob("*")):
        online = read_text_quiet(p / "online")
        if online is not None:
            power_supply[p.name] = online
    ass_hashes = {}
    if ctx.ass_dir and ctx.ass_dir.is_dir():
        for ep in ctx.video_map():
            try:
                a = ctx.find_ass(ep)
                ass_hashes[a.name] = {"path": str(a), "sha256": sha256_file(a)}
            except SystemExit:
                pass
    data = {
        "timestamp": iso_now(),
        "platform": ctx.platform,
        "system": platform.system(),
        "release": platform.release(),
        "version": platform.version(),
        "machine": platform.machine(),
        "cpu_model": cpu_model(),
        "physical_cores": physical_cores(),
        "logical_cores": os.cpu_count(),
        "mem_total_gib": round(mem_total_bytes() / (1024 ** 3), 2) if mem_total_bytes() else None,
        "hostname": platform.node(),
        "python": sys.version.split()[0],
        "node": {"path": ctx.node, "version": node_v.strip() if rc_n == 0 else None},
        "ffmpeg": {"path": ctx.ffmpeg, "version": ff_v.splitlines()[0].strip() if rc_f == 0 and ff_v else None},
        "ffprobe": {"path": ctx.ffprobe, "version": fp_v.splitlines()[0].strip() if rc_p == 0 and fp_v else None},
        "sherpa_onnx_node": sherpa_version,
        "skill_dir": str(ctx.skill_dir),
        "model_dir": str(model_dir) if model_dir else None,
        "models": models,
        "videos_dir": str(ctx.videos_dir),
        "videos": videos,
        "ass_dir": str(ctx.ass_dir) if ctx.ass_dir else None,
        "ass": ass_hashes,
        "power": {
            "governors": governors,
            "epp": epp,
            "platform_profile": read_text_quiet("/sys/firmware/acpi/platform_profile"),
            "power_supply_online": power_supply,
            "intel_pstate_no_turbo": read_text_quiet("/sys/devices/system/cpu/intel_pstate/no_turbo"),
            "pkg_temp_control": read_text_quiet("/sys/class/thermal/thermal_zone0/type"),
        },
    }
    out = ctx.out_root / "env.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"env -> {out}")
    print(f"platform={ctx.platform} cpu={data['cpu_model']} logical={data['logical_cores']} "
          f"physical={data['physical_cores']} mem={data['mem_total_gib']}GiB")
    print(f"node={data['node']['version']} ffmpeg={data['ffmpeg']['version']}")
    print(f"videos={len(videos)} models={'OK' if models else 'MISSING'} governors={governors}")
    for v in videos:
        print(f"  {v['name']:8s} {v['duration_s']:9.2f}s {v['bytes']/1048576:7.1f}MB sha256={v['sha256'][:16]}…")


# ---------------------------------------------------------------------------
# ASR
# ---------------------------------------------------------------------------
def asr_command(ctx: Context, workdir: Path, threads: int) -> tuple[list[str], dict]:
    script = ctx.find_skill_script("transcribe.mjs")
    cmd = [ctx.node, str(script)]
    env = ctx.base_env({"THREADS": str(threads)})
    return cmd, env


def prepare_asr_workdir(workdir: Path, wav: Path):
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    os.symlink(str(wav), str(workdir / "audio16k.wav"))


def summarize_segment_outputs(ctx: Context, episodes: list[str], run_dirs: dict[str, Path]) -> tuple[dict, list[dict]]:
    infos = {}
    for ep in episodes:
        info = segments_info(run_dirs[ep] / "segments.json")
        info["dir"] = str(run_dirs[ep])
        infos[ep] = info
    sig_parts = []
    ok_all = True
    for ep in episodes:
        i = infos[ep]
        if not i.get("ok"):
            ok_all = False
        sig_parts.append(f"{ep}:{i.get('segments')}:{i.get('text_sha')}")
    sig = hashlib.sha256("|".join(sig_parts).encode()).hexdigest()[:16]
    return {"episodes": infos, "signature": sig, "segments_total": sum(infos[e].get("segments", 0) for e in episodes),
            "all_ok": ok_all}, infos


def pick_asr_episode_jobs(ctx: Context, episodes: list[str], threads: int, run_dir: Path,
                           wav_cache: Path, vmap: dict[str, Path]) -> list[dict]:
    jobs = []
    for ep in episodes:
        wd = run_dir / ep
        wav = ensure_audio(ctx, vmap[ep], wav_cache)
        prepare_asr_workdir(wd, wav)
        cmd, env = asr_command(ctx, wd, threads)
        jobs.append({
            "name": ep, "cmd": cmd, "cwd": wd, "env": env,
            "log_path": wd / "transcribe.log",
        })
    return jobs


def cmd_asr_pilot(ctx: Context, args):
    vmap = ctx.video_map()
    durations = {ep: video_duration(ctx, p) for ep, p in vmap.items()}
    sorted_eps = sorted(vmap, key=lambda e: durations[e])
    single_ep = args.single_episode or sorted_eps[0]
    if single_ep not in vmap:
        raise SystemExit(f"--single-episode {single_ep} 不存在；可选: {', '.join(vmap)}")
    batch_eps = parse_csv_arg(args.batch_episodes) if args.batch_episodes else sorted_eps[:4]
    for ep in batch_eps:
        if ep not in vmap:
            raise SystemExit(f"--batch-episodes 中 {ep} 不存在")
    batch_eps = sorted(batch_eps, key=lambda e: -durations[e])  # LPT 长集优先
    single_threads = [int(x) for x in parse_csv_arg(args.single_threads, int)]
    batch_workers = [int(x) for x in parse_csv_arg(args.batch_workers, int)]
    batch_threads = int(args.batch_threads)
    repeats = max(1, int(args.single_repeats))
    wav_cache = ctx.out_root / "cache" / "audio16k"
    pilot_root = ctx.out_root / "pilot" / "asr"
    monitor = Monitor(ctx)
    rows = []

    if not args.skip_single:
        print(f"== ASR pilot 单进程: episode={single_ep} ({durations[single_ep]:.1f}s) threads={single_threads} repeats={repeats}", flush=True)
        for r in range(1, repeats + 1):
            for T in single_threads:
                stage = f"asr-pilot:single:{single_ep}:T{T}:r{r}"
                run_dir = pilot_root / "single" / f"T{T}-r{r}"
                jobs = pick_asr_episode_jobs(ctx, [single_ep], T, run_dir, wav_cache, vmap)
                monitor.start(stage)
                try:
                    res = run_pool(ctx, jobs, max_workers=1)
                finally:
                    monitor.stop()
                ms = monitor.summary(stage)
                agg = aggregate_records(res["jobs"], res["stage_wall"], {})
                sinfo, _ = summarize_segment_outputs(ctx, [single_ep], {single_ep: run_dir / single_ep})
                row = {
                    "mode": "single", "label": single_ep, "episodes": single_ep,
                    "workers": 1, "threads": T, "repeat": r,
                    "duration_s": round(durations[single_ep], 3),
                    "wall_s": agg["wall_s"], "user_s": agg["user_s"], "sys_s": agg["sys_s"],
                    "cpu_s": agg["cpu_s"], "maxrss_kb": agg["maxrss_kb"],
                    "effective_cores": agg["effective_cores"],
                    "xRT": round(durations[single_ep] / agg["wall_s"], 2) if agg["wall_s"] > 0 else 0,
                    "segments": sinfo["segments_total"], "text_sha": sinfo["signature"],
                    "segments_per_ep": json.dumps({single_ep: sinfo["episodes"][single_ep]["segments"]}),
                    "text_sha_per_ep": json.dumps({single_ep: sinfo["episodes"][single_ep]["text_sha"]}),
                    "ok": agg["ok"] and sinfo["all_ok"], "notes": "",
                    "work_dir": rel_or_abs(run_dir),
                }
                row.update(ms)
                rows.append(row)
                print(f"  T={T:2d} r={r} wall={row['wall_s']:6.2f}s xRT={row['xRT']:6.1f} eff={row['effective_cores']:5.2f} cores "
                      f"segs={row['segments']} ok={row['ok']}", flush=True)

    if not args.skip_batch:
        print(f"== ASR pilot 批量: episodes={batch_eps} durations={[round(durations[e],1) for e in batch_eps]} "
              f"workers={batch_workers} T={batch_threads}", flush=True)
        for rw in range(1, max(1, int(args.batch_repeats)) + 1):
            for W in batch_workers:
                stage = f"asr-pilot:batch:{W}w{len(batch_eps)}e:T{batch_threads}:r{rw}"
                run_dir = pilot_root / "batch" / f"w{W}-r{rw}"
                jobs = pick_asr_episode_jobs(ctx, batch_eps, batch_threads, run_dir, wav_cache, vmap)
                monitor.start(stage)
                try:
                    res = run_pool(ctx, jobs, max_workers=W)
                finally:
                    monitor.stop()
                ms = monitor.summary(stage)
                agg = aggregate_records(res["jobs"], res["stage_wall"], {})
                sinfo, _ = summarize_segment_outputs(ctx, batch_eps, {e: run_dir / e for e in batch_eps})
                total_dur = sum(durations[e] for e in batch_eps)
                row = {
                    "mode": "batch", "label": "+".join(batch_eps), "episodes": "+".join(batch_eps),
                    "workers": W, "threads": batch_threads, "repeat": rw,
                    "duration_s": round(total_dur, 3),
                    "wall_s": agg["wall_s"], "user_s": agg["user_s"], "sys_s": agg["sys_s"],
                    "cpu_s": agg["cpu_s"], "maxrss_kb": agg["maxrss_kb"],
                    "effective_cores": agg["effective_cores"],
                    "xRT": round(total_dur / agg["wall_s"], 2) if agg["wall_s"] > 0 else 0,
                    "segments": sinfo["segments_total"], "text_sha": sinfo["signature"],
                    "segments_per_ep": json.dumps({e: sinfo["episodes"][e]["segments"] for e in batch_eps}),
                    "text_sha_per_ep": json.dumps({e: sinfo["episodes"][e]["text_sha"] for e in batch_eps}),
                    "ok": agg["ok"] and sinfo["all_ok"],
                    "notes": "job_walls=" + agg["job_walls"],
                    "work_dir": rel_or_abs(run_dir),
                }
                row.update(ms)
                rows.append(row)
                print(f"  workers={W} r={rw} wall={row['wall_s']:6.2f}s xRT={row['xRT']:6.1f} eff={row['effective_cores']:5.2f} cores "
                      f"job_walls={agg['job_walls']} ok={row['ok']}", flush=True)

    out_csv = ctx.out_root / "asr-pilot.csv"
    write_csv(out_csv, rows)
    # 文本一致性：单进程各 T 与 batch 各 workers 分别比较
    validation = {"single": {}, "batch": {}}
    single_rows = [r for r in rows if r["mode"] == "single"]
    if single_rows:
        ref = next((r for r in single_rows if r["threads"] == 4), single_rows[0])
        validation["single"] = {
            "reference": f"T={ref['threads']}",
            "variants": {
                f"T={r['threads']}/r{r['repeat']}": {
                    "segments": r["segments"], "same_as_ref": r["text_sha"] == ref["text_sha"],
                    "text_sha": r["text_sha"],
                } for r in single_rows
            },
        }
    batch_rows = [r for r in rows if r["mode"] == "batch"]
    if batch_rows:
        ref = batch_rows[0]
        validation["batch"] = {
            "reference": f"workers={ref['workers']}",
            "variants": {
                f"workers={r['workers']}/r{r['repeat']}": {
                    "segments": r["segments"], "same_as_ref": r["text_sha"] == ref["text_sha"],
                    "text_sha": r["text_sha"],
                } for r in batch_rows
            },
        }
    val_path = ctx.out_root / "asr-pilot-validation.json"
    val_path.write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"asr-pilot rows={len(rows)} -> {out_csv}; validation -> {val_path}")


def cmd_asr_full(ctx: Context, args):
    vmap = ctx.video_map()
    durations = {ep: video_duration(ctx, p) for ep, p in vmap.items()}
    episodes = sorted(vmap, key=lambda e: -durations[e])  # LPT
    workers = max(1, int(args.workers))
    threads = int(args.threads)
    repeats = max(1, int(args.repeats))
    label = sanitize_name(args.label or f"w{workers}-t{threads}")
    out_root = ctx.out_root / "asr-full" / label
    wav_cache = ctx.out_root / "cache" / "audio16k"
    monitor = Monitor(ctx)
    rows = []
    run_signatures = {}
    for r in range(1, repeats + 1):
        stage = f"asr-full:{label}:r{r}"
        run_dir = out_root / f"run{r}"
        if run_dir.exists():
            shutil.rmtree(run_dir)
        run_dir.mkdir(parents=True, exist_ok=True)
        jobs = pick_asr_episode_jobs(ctx, episodes, threads, run_dir, wav_cache, vmap)
        monitor.start(stage)
        try:
            res = run_pool(ctx, jobs, max_workers=workers)
        finally:
            monitor.stop()
        ms = monitor.summary(stage)
        agg = aggregate_records(res["jobs"], res["stage_wall"], {})
        sinfo, _ = summarize_segment_outputs(ctx, episodes, {e: run_dir / e for e in episodes})
        total_dur = sum(durations[e] for e in episodes)
        row = {
            "label": label, "run": r, "workers": workers, "threads": threads,
            "episodes_count": len(episodes), "duration_s": round(total_dur, 3),
            "wall_s": agg["wall_s"], "user_s": agg["user_s"], "sys_s": agg["sys_s"],
            "cpu_s": agg["cpu_s"], "maxrss_kb": agg["maxrss_kb"],
            "effective_cores": agg["effective_cores"],
            "xRT": round(total_dur / agg["wall_s"], 2) if agg["wall_s"] > 0 else 0,
            "xRT_per_core": round((total_dur / agg["wall_s"]) / agg["effective_cores"], 3) if agg["effective_cores"] and agg["wall_s"] > 0 else 0,
            "segments_total": sinfo["segments_total"], "text_signature": sinfo["signature"],
            "ok": agg["ok"] and sinfo["all_ok"],
            "notes": "job_walls=" + agg["job_walls"],
            "run_dir": rel_or_abs(run_dir),
        }
        row.update(ms)
        rows.append(row)
        # 详细校验
        val = {"run": r, "stage": stage, "workers": workers, "threads": threads,
               "wall_s": row["wall_s"], "segments": {e: sinfo["episodes"][e] for e in episodes},
               "job_records": res["jobs"], "monitor": ms}
        (run_dir / "run.json").write_text(json.dumps(val, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        run_signatures[r] = sinfo["episodes"]
        print(f"  {label} r{r} wall={row['wall_s']:7.2f}s xRT={row['xRT']:6.1f} eff={row['effective_cores']:5.2f} cores "
              f"segs={row['segments_total']} ok={row['ok']}", flush=True)

    # 重复间一致性
    consistency = {}
    if repeats > 1:
        base = run_signatures[1]
        for r in range(2, repeats + 1):
            cur = run_signatures[r]
            diff = [e for e in episodes if cur[e].get("text_sha") != base[e].get("text_sha")
                    or cur[e].get("segments") != base[e].get("segments")]
            consistency[f"r{r}_vs_r1"] = {"same": len(diff) == 0, "diff_episodes": diff}
    out_csv = ctx.out_root / f"asr-full-{label}.csv"
    write_csv(out_csv, rows)
    val_path = out_root / "validation.json"
    val_path.write_text(json.dumps({"label": label, "workers": workers, "threads": threads,
                                     "runs": repeats, "consistency": consistency,
                                     "episodes": {e: {"duration_s": durations[e]} for e in episodes},
                                     "rows": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"asr-full rows={len(rows)} -> {out_csv}; validation -> {val_path}")


# ---------------------------------------------------------------------------
# 烧录
# ---------------------------------------------------------------------------
def burn_args(threads, tune, audio):
    args = ["-hide_banner", "-loglevel", "error", "-y"]
    if str(threads) != "auto":
        args += ["-threads", str(threads)]
    args += ["-i", "input.mp4", "-vf", "ass=sub.ass", "-c:v", "libx264",
             "-preset", "veryfast", "-crf", "21"]
    if str(tune) == "stillimage":
        args += ["-tune", "stillimage"]
    if str(audio) == "copy":
        args += ["-c:a", "copy"]
    elif str(audio) == "aac160":
        args += ["-c:a", "aac", "-b:a", "160k"]
    else:
        raise SystemExit(f"未知 --audio: {audio}（copy|aac160）")
    if str(threads) != "auto":
        args += ["-threads", str(threads)]
    args += ["-movflags", "+faststart"]
    return args


def make_clip(ctx: Context, video: Path, out: Path, seconds: float):
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and out.stat().st_size > 1024:
        return
    cmd = [ctx.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
           "-ss", "0", "-t", str(seconds), "-i", str(video),
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)]
    ctx.log_command(cmd)
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        raise SystemExit(f"生成 60s 试点片失败: {p.stderr[:300]}")


def cmd_burn_pilot(ctx: Context, args):
    vmap = ctx.video_map()
    durations = {ep: video_duration(ctx, p) for ep, p in vmap.items()}
    ep = args.episode or sorted(vmap, key=lambda e: durations[e])[0]
    if ep not in vmap:
        raise SystemExit(f"--episode {ep} 不存在")
    ass = ctx.find_ass(ep)
    clip_seconds = float(args.clip_seconds)
    pilot_dir = ctx.out_root / "pilot" / "burn"
    pilot_dir.mkdir(parents=True, exist_ok=True)
    clip = pilot_dir / f"clip{int(clip_seconds)}.mp4"
    make_clip(ctx, vmap[ep], clip, clip_seconds)
    clip_dur = video_duration(ctx, clip)
    in_link = pilot_dir / "input.mp4"
    sub_link = pilot_dir / "sub.ass"
    for link, target in ((in_link, clip), (sub_link, ass)):
        if link.exists() or link.is_symlink():
            link.unlink()
        os.symlink(str(target), str(link))

    workers_list = [int(x) for x in parse_csv_arg(args.workers, int)]
    threads_list = parse_csv_arg(args.threads)
    tunes_list = parse_csv_arg(args.tunes)
    audio_list = parse_csv_arg(args.audio)
    repeats = max(1, int(args.repeats))
    warmup = max(0, int(args.warmup))
    label = sanitize_name(args.label or "pilot")
    out_dir = pilot_dir / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    monitor = Monitor(ctx)

    def run_one(W, T, tune, audio, repeat, keep=True, is_warmup=False):
        stage = f"burn-pilot:{label}:{W}w:{T}t:{tune}:{audio}:r{repeat}"
        cfg_id = f"w{W}_t{T}_{tune}_{audio}_r{repeat}"
        jobs = []
        stage_dir = pilot_dir / "work" / cfg_id
        stage_dir.mkdir(parents=True, exist_ok=True)
        outs = []
        for i in range(W):
            outname = stage_dir / f"out_c{i}.mp4"
            if outname.exists():
                outname.unlink()
            cmd = [ctx.ffmpeg] + burn_args(T, tune, audio) + [str(outname)]
            jobs.append({"name": f"c{i}", "cmd": cmd, "cwd": pilot_dir,
                         "env": ctx.base_env(), "log_path": stage_dir / f"c{i}.log"})
            outs.append(outname)
        if not is_warmup:
            monitor.start(stage)
        try:
            res = run_pool(ctx, jobs, max_workers=W)
        finally:
            if not is_warmup:
                monitor.stop()
        if is_warmup:
            shutil.rmtree(stage_dir, ignore_errors=True)
            return None
        ms = monitor.summary(stage)
        agg = aggregate_records(res["jobs"], res["stage_wall"], {})
        canon = out_dir / f"canonical_{cfg_id}.mp4"
        if outs[0].exists():
            shutil.move(str(outs[0]), str(canon))
        for o in outs[1:]:
            try:
                o.unlink()
            except FileNotFoundError:
                pass
        shutil.rmtree(stage_dir, ignore_errors=True)
        valid = probe_media(ctx, canon) if canon.exists() else {}
        out_bytes = valid.get("size_bytes") or 0
        row = {
            "label": label, "config_id": cfg_id, "episode": ep,
            "audio": audio, "workers": W, "threads": T, "tune": tune,
            "repeat": repeat, "clip_seconds": round(clip_dur, 3),
            "wall_s": agg["wall_s"], "user_s": agg["user_s"], "sys_s": agg["sys_s"],
            "cpu_s": agg["cpu_s"], "maxrss_kb": agg["maxrss_kb"],
            "effective_cores": agg["effective_cores"],
            "xRT_aggregate": round(W * clip_dur / agg["wall_s"], 2) if agg["wall_s"] > 0 else 0,
            "per_job_xRT": round((W * clip_dur / agg["wall_s"]) / W, 2) if agg["wall_s"] > 0 else 0,
            "out_MB": round(out_bytes / 1048576, 3) if out_bytes else "",
            "out_vcodec": valid.get("vcodec") or "",
            "out_acodec": valid.get("acodec") or "",
            "out_duration_s": valid.get("duration_s") or "",
            "duration_diff_s": round(abs((valid.get("duration_s") or 0) - clip_dur), 3) if valid.get("duration_s") else "",
            "ok": agg["ok"] and canon.exists() and abs((valid.get("duration_s") or 0) - clip_dur) < 0.25,
            "notes": "job_walls=" + agg["job_walls"],
            "canonical": rel_or_abs(canon),
        }
        row.update(ms)
        return row

    # 热身（不计入）
    for _ in range(warmup):
        run_one(1, "auto", "off", audio_list[0], 0, is_warmup=True)

    rows = []
    combos = []
    for W in workers_list:
        for T in threads_list:
            for tune in tunes_list:
                for audio in audio_list:
                    combos.append((W, T, tune, audio))
    print(f"== burn pilot matrix: episode={ep} clip={clip_dur:.2f}s combos={len(combos)} repeats={repeats}", flush=True)
    # repeats 外层 -> 配置交错，减少漂移
    for r in range(1, repeats + 1):
        for W, T, tune, audio in combos:
            row = run_one(W, T, tune, audio, r)
            rows.append(row)
            print(f"  {row['config_id']:34s} wall={row['wall_s']:6.2f}s xRT={row['xRT_aggregate']:6.1f} "
                  f"eff={row['effective_cores']:5.2f} size={row['out_MB']}MB ok={row['ok']}", flush=True)
    out_csv = ctx.out_root / f"burn-pilot-{label}.csv"
    write_csv(out_csv, rows)
    print(f"burn-pilot rows={len(rows)} -> {out_csv}")


def cmd_burn_full(ctx: Context, args):
    vmap = ctx.video_map()
    durations = {ep: video_duration(ctx, p) for ep, p in vmap.items()}
    episodes = sorted(vmap, key=lambda e: -durations[e])  # LPT
    ass_map = {ep: ctx.find_ass(ep) for ep in episodes}
    workers = max(1, int(args.workers))
    threads = str(args.threads)
    tune = str(args.tune)
    audio = str(args.audio)
    repeats = max(1, int(args.repeats))
    label = sanitize_name(args.label or f"w{workers}-t{threads}-{tune}-{audio}")
    out_root = ctx.out_root / "burn-full" / label
    monitor = Monitor(ctx)
    rows = []
    for r in range(1, repeats + 1):
        stage = f"burn-full:{label}:r{r}"
        run_dir = out_root / f"run{r}"
        if run_dir.exists():
            shutil.rmtree(run_dir)
        run_dir.mkdir(parents=True, exist_ok=True)
        jobs = []
        for ep in episodes:
            wd = run_dir / ep
            wd.mkdir(parents=True, exist_ok=True)
            for link, target in ((wd / "input.mp4", vmap[ep]), (wd / "sub.ass", ass_map[ep])):
                if link.exists() or link.is_symlink():
                    link.unlink()
                os.symlink(str(target), str(link))
            cmd = [ctx.ffmpeg] + burn_args(threads, tune, audio) + ["out.mp4"]
            jobs.append({"name": ep, "cmd": cmd, "cwd": wd, "env": ctx.base_env(),
                         "log_path": wd / "burn.log"})
        monitor.start(stage)
        try:
            res = run_pool(ctx, jobs, max_workers=workers)
        finally:
            monitor.stop()
        ms = monitor.summary(stage)
        agg = aggregate_records(res["jobs"], res["stage_wall"], {})
        total_dur = sum(durations[e] for e in episodes)
        # 产物校验
        val_eps = {}
        all_valid = True
        out_total = 0
        max_dur_diff = 0.0
        for ep in episodes:
            outp = run_dir / ep / "out.mp4"
            valid = probe_media(ctx, outp) if outp.exists() else {"error": "out.mp4 不存在"}
            src_dur = durations[ep]
            dur_diff = abs((valid.get("duration_s") or 0) - src_dur) if valid.get("duration_s") else None
            ok_ep = (outp.exists() and valid.get("vcodec") == "h264" and valid.get("acodec") is not None
                     and dur_diff is not None and dur_diff < 0.2)
            if not ok_ep:
                all_valid = False
            out_total += valid.get("size_bytes") or 0
            if dur_diff is not None:
                max_dur_diff = max(max_dur_diff, dur_diff)
            val_eps[ep] = {"ok": ok_ep, "duration_diff_s": dur_diff, **valid}
        row = {
            "label": label, "run": r, "workers": workers, "threads": threads,
            "tune": tune, "audio": audio, "episodes_count": len(episodes),
            "duration_s": round(total_dur, 3),
            "wall_s": agg["wall_s"], "user_s": agg["user_s"], "sys_s": agg["sys_s"],
            "cpu_s": agg["cpu_s"], "maxrss_kb": agg["maxrss_kb"],
            "effective_cores": agg["effective_cores"],
            "xRT": round(total_dur / agg["wall_s"], 2) if agg["wall_s"] > 0 else 0,
            "xRT_per_core": round((total_dur / agg["wall_s"]) / agg["effective_cores"], 3) if agg["effective_cores"] and agg["wall_s"] > 0 else 0,
            "out_total_mb": round(out_total / 1048576, 2),
            "max_duration_diff_s": round(max_dur_diff, 3),
            "valid_all": all_valid,
            "ok": agg["ok"] and all_valid,
            "notes": "job_walls=" + agg["job_walls"],
            "run_dir": rel_or_abs(run_dir),
        }
        row.update(ms)
        rows.append(row)
        val = {"stage": stage, "row": row, "episodes": val_eps,
               "job_records": res["jobs"], "monitor": ms}
        (run_dir / "validation.json").write_text(json.dumps(val, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  {label} r{r} wall={row['wall_s']:7.2f}s xRT={row['xRT']:6.2f} eff={row['effective_cores']:5.2f} cores "
              f"out={row['out_total_mb']}MB valid={row['valid_all']} ok={row['ok']}", flush=True)
    out_csv = ctx.out_root / f"burn-full-{label}.csv"
    write_csv(out_csv, rows)
    print(f"burn-full rows={len(rows)} -> {out_csv}")


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------
def fmt_num(v, nd=1):
    try:
        return f"{float(v):.{nd}f}"
    except Exception:
        return ""


def cmd_report(ctx: Context, args):
    env_path = ctx.out_root / "env.json"
    env = json.loads(env_path.read_text(encoding="utf-8")) if env_path.exists() else {}
    lines = []
    lines.append("# V3 benchmark 自动汇总（原始数据）\n")
    lines.append(f"- 平台: `{ctx.platform}`")
    if env:
        lines.append(f"- CPU: {env.get('cpu_model')} / 物理核 {env.get('physical_cores')} / 逻辑核 {env.get('logical_cores')} / 内存 {env.get('mem_total_gib')} GiB")
        lines.append(f"- Node: {env.get('node', {}).get('version')} | ffmpeg: {env.get('ffmpeg', {}).get('version')} | sherpa-onnx-node: {env.get('sherpa_onnx_node')}")
        lines.append(f"- 电源状态: `{json.dumps(env.get('power', {}), ensure_ascii=False)}`")
    lines.append("")

    def add_csv_table(title, path, key_fields, value_fields):
        if not path.exists():
            return
        rows = read_csv(path)
        if not rows:
            return
        lines.append(f"## {title}（{path.name}）\n")
        groups = {}
        for r in rows:
            k = tuple(r.get(f, "") for f in key_fields)
            groups.setdefault(k, []).append(r)
        header = list(key_fields) + ["n"] + [f"{v}(median)" for v in value_fields]
        lines.append("| " + " | ".join(header) + " |")
        lines.append("|" + "|".join(["---"] * len(header)) + "|")
        for k, rs in groups.items():
            vals = []
            for vf in value_fields:
                nums = [fnum(x.get(vf)) for x in rs if fnum(x.get(vf)) is not None]
                vals.append(fmt_num(statistics.median(nums), 2) if nums else "")
            lines.append("| " + " | ".join(list(k) + [str(len(rs))] + vals) + " |")
        lines.append("")

    add_csv_table("ASR pilot", ctx.out_root / "asr-pilot.csv",
                  ["mode", "label", "workers", "threads"],
                  ["wall_s", "xRT", "effective_cores", "segments"])
    for p in sorted(ctx.out_root.glob("burn-pilot-*.csv")):
        add_csv_table("Burn pilot " + p.stem.replace("burn-pilot-", ""), p,
                      ["audio", "workers", "threads", "tune"],
                      ["wall_s", "xRT_aggregate", "effective_cores", "out_MB"])
    for p in sorted(ctx.out_root.glob("asr-full-*.csv")):
        add_csv_table("ASR full " + p.stem.replace("asr-full-", ""), p,
                      ["label", "workers", "threads"],
                      ["wall_s", "xRT", "effective_cores", "xRT_per_core"])
    for p in sorted(ctx.out_root.glob("burn-full-*.csv")):
        add_csv_table("Burn full " + p.stem.replace("burn-full-", ""), p,
                      ["label", "workers", "threads", "tune", "audio"],
                      ["wall_s", "xRT", "effective_cores", "xRT_per_core", "out_total_mb"])
    # 监控峰值（按 stage 汇总）
    if ctx.monitor_csv.exists():
        mrows = read_csv(ctx.monitor_csv)
        stages = []
        seen = set()
        for r in mrows:
            st = r.get("stage")
            if st and st not in seen:
                seen.add(st)
                stages.append(st)
        lines.append("## 监控峰值（monitor.csv）\n")
        lines.append("| stage | samples | peak_load1 | max_busy% | avg_freq | max_pkg_temp | max_temp | max_fan |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for st in stages:
            rs = [r for r in mrows if r.get("stage") == st]
            def mx(k):
                v = [fnum(r.get(k)) for r in rs if fnum(r.get(k)) is not None]
                return fmt_num(max(v), 1) if v else ""
            def av(k):
                v = [fnum(r.get(k)) for r in rs if fnum(r.get(k)) is not None]
                return fmt_num(statistics.mean(v), 1) if v else ""
            lines.append(f"| {st} | {len(rs)} | {mx('load1')} | {mx('cpu_busy_pct')} | {av('avg_freq_mhz')} | {mx('package_temp_c')} | {mx('max_temp_c')} | {mx('fan1_rpm')} |")
        lines.append("")
    out = ctx.out_root / "report-auto.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"report -> {out}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def add_common(p: argparse.ArgumentParser, videos_required=False, ass_required=False):
    p.add_argument("--out", default=str(DEFAULT_OUT), help="基准产物根目录（默认 bench-v3；自动追加平台子目录）")
    p.add_argument("--videos", required=videos_required, help="视频目录（mp4）")
    p.add_argument("--ass-dir", required=ass_required, help="ASS 字幕目录（<集名>.ass 或 <集名>/<集名>.ass）")
    p.add_argument("--skill-dir", default=None, help="skill 目录（默认仓库下 skill/）")
    p.add_argument("--ffmpeg", default="ffmpeg", help="ffmpeg 路径（默认 PATH）")
    p.add_argument("--ffprobe", default="ffprobe", help="ffprobe 路径（默认 PATH）")
    p.add_argument("--node", default="node", help="node 路径（默认 PATH）")
    p.add_argument("--monitor-interval", type=float, default=1.0, help="资源采样间隔秒（默认 1）")


def build_parser():
    ap = argparse.ArgumentParser(description="V3 ASR + 硬字幕烧录优化与公平基准（跨平台）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("env", help="记录环境与输入/模型 SHA256")
    add_common(p, videos_required=True)

    p = sub.add_parser("asr-pilot", help="ASR 单进程线程扫描 + 批量 workers 扫描")
    add_common(p, videos_required=True)
    p.add_argument("--single-episode", default=None, help="单进程扫描集（默认最短集）")
    p.add_argument("--single-threads", default="4,6,8,10")
    p.add_argument("--single-repeats", type=int, default=2)
    p.add_argument("--batch-episodes", default=None, help="批量试点集，逗号分隔（默认 4 个最短集）")
    p.add_argument("--batch-workers", default="2,3,4")
    p.add_argument("--batch-threads", type=int, default=4)
    p.add_argument("--batch-repeats", type=int, default=1)
    p.add_argument("--skip-single", action="store_true")
    p.add_argument("--skip-batch", action="store_true")

    p = sub.add_parser("burn-pilot", help="60s 试点片上的烧录矩阵 / 重复 / 音频策略")
    add_common(p, videos_required=True, ass_required=True)
    p.add_argument("--episode", default=None, help="试点集（默认最短集）")
    p.add_argument("--clip-seconds", type=float, default=60)
    p.add_argument("--workers", default="1,2,3,4")
    p.add_argument("--threads", default="auto,4,6,8,10")
    p.add_argument("--tunes", default="off,stillimage")
    p.add_argument("--audio", default="copy", help="copy,aac160（可多个，用于交错 ABBA）")
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--warmup", type=int, default=1)
    p.add_argument("--label", default="pilot")

    p = sub.add_parser("asr-full", help="完整集数 ASR")
    add_common(p, videos_required=True)
    p.add_argument("--workers", type=int, required=True)
    p.add_argument("--threads", type=int, required=True)
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--label", default=None)

    p = sub.add_parser("burn-full", help="完整集数硬字幕烧录")
    add_common(p, videos_required=True, ass_required=True)
    p.add_argument("--workers", type=int, required=True)
    p.add_argument("--threads", default="auto")
    p.add_argument("--tune", default="off", choices=["off", "stillimage"])
    p.add_argument("--audio", default="copy", choices=["copy", "aac160"])
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--label", default=None)

    p = sub.add_parser("report", help="根据 CSV 生成 report-auto.md")
    add_common(p)
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    ctx = Context(args)
    if args.cmd == "env":
        cmd_env(ctx)
    elif args.cmd == "asr-pilot":
        cmd_asr_pilot(ctx, args)
    elif args.cmd == "asr-full":
        cmd_asr_full(ctx, args)
    elif args.cmd == "burn-pilot":
        cmd_burn_pilot(ctx, args)
    elif args.cmd == "burn-full":
        cmd_burn_full(ctx, args)
    elif args.cmd == "report":
        cmd_report(ctx, args)
    else:
        ap.error("未知子命令")


if __name__ == "__main__":
    main()
