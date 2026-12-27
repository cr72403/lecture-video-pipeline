#!/bin/bash
# Linux 性能基准：对同一组讲课视频分别测 V1/V2 转写与硬字幕烧录耗时。
# 用法：bash scripts/benchmark-linux.sh <视频目录> <输出目录>
# 环境变量：
#   V1_THREADS（默认 min(10, nproc)）、V2_THREADS（默认 4）、SKIP_V2=1 可跳过 V2 转写对照
# 不做：下载视频、模型下载、AI 校对、讲解笔记（这些不影响本地 CPU 性能对比）
set -u

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SKILL_DIR="${SKILL_DIR:-$REPO_DIR/skill}"
V1_THREADS="${V1_THREADS:-$(( $(nproc 2>/dev/null || getconf _NPROCESSORS_ONLN) < 10 ? $(nproc 2>/dev/null || getconf _NPROCESSORS_ONLN) : 10 ))}"
V2_THREADS="${V2_THREADS:-4}"
SKIP_V2="${SKIP_V2:-0}"

if [ $# -lt 2 ]; then
  echo "用法: $0 <视频目录> <输出目录>" >&2
  echo "示例: $0 ~/videos/gaoshu-v1 ~/bench-out" >&2
  exit 2
fi
VID_DIR="$(cd "$1" 2>/dev/null && pwd)" || { echo "找不到视频目录: $1" >&2; exit 1; }
OUT_DIR="$2"
mkdir -p "$OUT_DIR"

for c in node ffmpeg ffprobe; do
  command -v "$c" >/dev/null 2>&1 || { echo "缺少命令: $c" >&2; exit 1; }
done
[ -x /usr/bin/time ] || { echo "缺少 /usr/bin/time（apt install time）" >&2; exit 1; }
for f in transcribe.mjs build_srt.mjs make_final.mjs; do
  [ -f "$SKILL_DIR/scripts/$f" ] || { echo "找不到 $SKILL_DIR/scripts/$f（检查 SKILL_DIR）" >&2; exit 1; }
done
if ! ffmpeg -hide_banner -filters 2>/dev/null | grep -q ' ass '; then
  echo "当前 ffmpeg 没有 ass 滤镜，请安装带 libass 的 ffmpeg" >&2; exit 1
fi
if ! ffmpeg -hide_banner -encoders 2>/dev/null | grep -q 'libx264'; then
  echo "当前 ffmpeg 没有 libx264 编码器" >&2; exit 1
fi

mapfile -t VIDEOS < <(find "$VID_DIR" -maxdepth 1 -type f -iname '*.mp4' | sort)
[ "${#VIDEOS[@]}" -gt 0 ] || { echo "视频目录里没有 mp4: $VID_DIR" >&2; exit 1; }

CSV="$OUT_DIR/benchmark-results.csv"
echo "episode,duration_s,audio_wall_s,audio_user_s,audio_sys_s,asr_v1_wall_s,asr_v1_user_s,asr_v1_sys_s,asr_v1_xRT,asr_v2_wall_s,asr_v2_user_s,asr_v2_sys_s,asr_v2_xRT,build_wall_s,burn_v1_wall_s,burn_v1_user_s,burn_v1_sys_s,burn_v2_wall_s,burn_v2_user_s,burn_v2_sys_s,hard_v1_MB,hard_v2_MB,hard_audio_v1,hard_audio_v2,note" > "$CSV"

cat > "$OUT_DIR/env.txt" <<EOF
date=$(date -Iseconds)
host=$(hostname)
uname=$(uname -a)
cpu=$(grep -m1 'model name' /proc/cpuinfo 2>/dev/null | cut -d: -f2- | sed 's/^ *//')
nproc=$(nproc 2>/dev/null || getconf _NPROCESSORS_ONLN)
mem=$(grep MemTotal /proc/meminfo 2>/dev/null | awk '{printf "%.1f GiB", $2/1048576}')
node=$(node -v)
ffmpeg=$(ffmpeg -version 2>/dev/null | head -1)
V1_THREADS=$V1_THREADS
V2_THREADS=$V2_THREADS
EOF
echo "环境信息 -> $OUT_DIR/env.txt"; cat "$OUT_DIR/env.txt"

run_timed() { # tf args...
  local tf="$1"; shift
  /usr/bin/time -f '%e %U %S %M' -o "$tf" "$@"
}
# 读取 /usr/bin/time -o 文件: 输出 4 个全局变量 T_WALL T_USER T_SYS T_RSS
read_time() {
  local tf="$1"
  read -r T_WALL T_USER T_SYS T_RSS < "$tf" || { T_WALL=NA; T_USER=NA; T_SYS=NA; T_RSS=NA; }
}
add_row() { # 追加一行，参数为 25 个字段
  local IFS=,
  echo "$*" >> "$CSV"
}

bench_one() {
  local mp4="$1"
  local base name safe
  base="$(basename "$mp4")"
  name="${base%.*}"
  safe="$(printf '%s' "$name" | sed 's/[^[:alnum:]_.-]/_/g')"
  local wd="$OUT_DIR/$safe"
  rm -rf "$wd"; mkdir -p "$wd"
  echo "==================== $base ===================="
  cd "$wd" || return 1
  ln -sf "$mp4" input.mp4

  local dur
  dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$mp4" 2>/dev/null | tr -d '\r\n')
  [ -n "$dur" ] || dur=0

  # 1) 抽音频
  run_timed t_audio.txt ffmpeg -hide_banner -loglevel error -y -i input.mp4 -vn -ac 1 -ar 16000 -c:a pcm_s16le audio16k.wav || return 2
  read_time t_audio.txt; local aw=$T_WALL au=$T_USER as=$T_SYS

  # 2) V1 ASR
  env THREADS="$V1_THREADS" /usr/bin/time -f '%e %U %S %M' -o t_asr_v1.txt node "$SKILL_DIR/scripts/transcribe.mjs" > asr_t10.log 2>&1 || return 3
  read_time t_asr_v1.txt; local v1w=$T_WALL v1u=$T_USER v1s=$T_SYS
  [ -f segments.json ] || return 3
  cp -f segments.json seg_t10.json
  local v1xrt
  v1xrt=$(awk -v d="$dur" -v w="$v1w" 'BEGIN{if(w>0) printf "%.1f", d/w; else print "NA"}')

  # 3) V2 ASR（同一份音频，THREADS=4）
  local v2w=NA v2u=NA v2s=NA v2xrt=NA
  if [ "$SKIP_V2" != "1" ]; then
    rm -f segments.json
    env THREADS="$V2_THREADS" /usr/bin/time -f '%e %U %S %M' -o t_asr_v2.txt node "$SKILL_DIR/scripts/transcribe.mjs" > asr_t4.log 2>&1 || return 4
    read_time t_asr_v2.txt; v2w=$T_WALL v2u=$T_USER v2s=$T_SYS
    [ -f segments.json ] || return 4
    cp -f segments.json seg_t4.json
    v2xrt=$(awk -v d="$dur" -v w="$v2w" 'BEGIN{if(w>0) printf "%.1f", d/w; else print "NA"}')
  else
    cp -f seg_t10.json segments.json
  fi

  # 4) build_srt（生成 cues.json）
  run_timed t_build.txt node "$SKILL_DIR/scripts/build_srt.mjs" > build.log 2>&1 || return 5
  read_time t_build.txt; local bw=$T_WALL
  local cues
  cues=$(node -e 'const fs=require("fs"); console.log(JSON.parse(fs.readFileSync("cues.json","utf8")).length)' 2>/dev/null || echo NA)

  # 5) 生成未校对 chunks → 复制成 fixed → make_final 生成 ASS
  node -e '
const fs=require("fs"); const cues=JSON.parse(fs.readFileSync("cues.json","utf8")); const PER=200;
fs.mkdirSync("chunks",{recursive:true}); fs.mkdirSync("fixed",{recursive:true});
let n=0; for(let i=0;i<cues.length;i+=PER){ n++;
  const body=cues.slice(i,i+PER).map((c,j)=>`${i+j+1}|${c.text}`).join("\n")+"\n";
  fs.writeFileSync(`chunks/chunk${n}.txt`,body); fs.writeFileSync(`fixed/chunk${n}.txt`,body);
}
console.log("chunks",n);' > chunks.log 2>&1 || return 6
  node "$SKILL_DIR/scripts/make_final.mjs" "$safe" "$safe" > make.log 2>&1 || return 6
  [ -f "$safe.ass" ] || return 6

  # 6) V1 硬字幕（音频重编码 aac 160k）
  run_timed t_burn_v1.txt ffmpeg -hide_banner -loglevel error -y -i input.mp4 -vf "ass=$safe.ass" \
    -c:v libx264 -preset veryfast -crf 21 -c:a aac -b:a 160k -movflags +faststart "${safe}_硬字幕_v1.mp4" || return 7
  read_time t_burn_v1.txt; local b1w=$T_WALL b1u=$T_USER b1s=$T_SYS

  # 7) V2 硬字幕（音频 -c:a copy）
  local b2w=NA b2u=NA b2s=NA
  if [ "$SKIP_V2" != "1" ]; then
    run_timed t_burn_v2.txt ffmpeg -hide_banner -loglevel error -y -i input.mp4 -vf "ass=$safe.ass" \
      -c:v libx264 -preset veryfast -crf 21 -c:a copy -movflags +faststart "${safe}_硬字幕_v2.mp4" || return 8
    read_time t_burn_v2.txt; b2w=$T_WALL b2u=$T_USER b2s=$T_SYS
  fi

  local h1="$wd/${safe}_硬字幕_v1.mp4" h2="$wd/${safe}_硬字幕_v2.mp4"
  local m1 m2 a1 a2
  m1=$(awk -v b="$(stat -c%s "$h1")" 'BEGIN{printf "%.2f", b/1048576}')
  a1=$(ffprobe -v error -select_streams a:0 -show_entries stream=codec_name -of csv=p=0 "$h1" 2>/dev/null | tr -d '\r\n')
  if [ "$SKIP_V2" != "1" ] && [ -f "$h2" ]; then
    m2=$(awk -v b="$(stat -c%s "$h2")" 'BEGIN{printf "%.2f", b/1048576}')
    a2=$(ffprobe -v error -select_streams a:0 -show_entries stream=codec_name -of csv=p=0 "$h2" 2>/dev/null | tr -d '\r\n')
  else m2=NA; a2=NA; fi

  add_row "$safe" "$dur" "$aw" "$au" "$as" "$v1w" "$v1u" "$v1s" "$v1xrt" "$v2w" "$v2u" "$v2s" "$v2xrt" "$bw" "$b1w" "$b1u" "$b1s" "$b2w" "$b2u" "$b2s" "$m1" "$m2" "$a1" "$a2" "OK"
  echo "OK $base duration=${dur}s asr_v1=${v1w}s(${v1xrt}x) asr_v2=${v2w}s(${v2xrt}x) burn_v1=${b1w}s burn_v2=${b2w}s"
}

for mp4 in "${VIDEOS[@]}"; do
  ( bench_one "$mp4" )
  rc=$?
  if [ "$rc" -ne 0 ]; then
    safe="$(basename "$mp4" .mp4 | sed 's/[^[:alnum:]_.-]/_/g')"
    echo "FAIL $mp4 (rc=$rc)"
    add_row "$safe" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "NA" "FAIL rc=$rc"
  fi
done

echo "完成：$CSV"
echo "汇总（awk）："
awk -F, 'NR==1{next} {n++; for(i=2;i<=22;i++) if($i=="NA"||$i=="") next} END{print "行数", n}' "$CSV" 2>/dev/null || true
