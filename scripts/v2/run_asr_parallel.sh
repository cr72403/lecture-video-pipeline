#!/bin/bash
# V2 参考脚本：最多 MAX_PARALLEL 个目录并行转写，每个进程 THREADS_PER_PROC 线程。
# 用法：scripts/v2/run_asr_parallel.sh <工作目录1> [工作目录2 ...]
# 目录内需已有 audio16k.wav；log 写到各目录 asr.log。
# 环境变量：MAX_PARALLEL（默认 2）、THREADS_PER_PROC（默认 4）、
#           SKILL_DIR（默认 ~/.config/opencode/skills/lecture-video-subtitles）
set -u
export PATH="$HOME/.local/bin:$PATH"
SK="${SKILL_DIR:-$HOME/.config/opencode/skills/lecture-video-subtitles}"
MAX="${MAX_PARALLEL:-2}"
THREADS_PER_PROC="${THREADS_PER_PROC:-4}"
if [ $# -lt 1 ]; then
  echo "用法: $0 <工作目录1> [工作目录2 ...]" >&2
  exit 1
fi
if [ ! -f "$SK/scripts/transcribe.mjs" ]; then
  echo "找不到 $SK/scripts/transcribe.mjs；请设 SKILL_DIR" >&2
  exit 1
fi
pids=()
for d in "$@"; do
  if [ ! -f "$d/audio16k.wav" ]; then
    echo "SKIP $d：缺少 audio16k.wav" >&2
    continue
  fi
  (
    cd "$d" || exit 1
    { /usr/bin/time -p env THREADS="$THREADS_PER_PROC" node "$SK/scripts/transcribe.mjs"; } > asr.log 2>&1
    rc=$?
    done_line=$(grep '^done:' asr.log | tail -1)
    real_line=$(grep '^real ' asr.log | tail -1)
    if [ $rc -eq 0 ]; then
      echo "OK $(basename "$d") | THREADS=$THREADS_PER_PROC | $done_line | $real_line"
    else
      echo "FAIL $(basename "$d") rc=$rc | 见 $d/asr.log" >&2
    fi
  ) &
  pids+=("$!")
  if [ "${#pids[@]}" -ge "$MAX" ]; then
    wait "${pids[0]}"
    pids=("${pids[@]:1}")
  fi
done
for p in "${pids[@]}"; do wait "$p"; done
echo "all done"
