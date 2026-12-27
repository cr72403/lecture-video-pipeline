#!/bin/bash
# V2 收尾：make_final → 软字幕 → 硬字幕（-c:a copy，libx264）→ 校验 + 抽帧
# 用法：scripts/v2/finish_episode_v2.sh <NAME>
#   工作目录 $OUT/${NAME}_字幕 内需有 input.mp4、fixed/、cues.json
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
HERE="$(cd "$(dirname "$0")" && pwd)"
SK="${SKILL_DIR:-$HOME/.config/opencode/skills/lecture-video-subtitles}"
OUT="${OUT_ROOT:-$HOME/Documents/视频字幕}"
NAME="$1"
D="$OUT/${NAME}_字幕"
cd "$D"
PLOG="$OUT/处理阶段.log"
t0=$(date +%s)
node "$SK/scripts/make_final.mjs" "$NAME" "$NAME" > make.log 2>&1 || { echo "MAKE_FAIL $NAME"; cat make.log; exit 1; }
t1=$(date +%s)
make_line=$(tail -1 make.log)
echo "MAKE_V2 $NAME: $make_line (${t1}-${t0}=$((t1-t0))s)" | tee -a "$PLOG"
t2=$(date +%s)
ffmpeg -hide_banner -loglevel error -y -i input.mp4 -i "$NAME.srt" \
  -c copy -c:s mov_text -metadata:s:s:0 language=chi -metadata:s:s:0 title="简体中文" \
  -movflags +faststart "${NAME}_软字幕.mp4"
t3=$(date +%s)
burn_out=$("$HERE/burn_hardsub_v2.sh" "$D" "$NAME")
t4=$(date +%s)
echo "BURN_V2 $NAME: soft=$((t3-t2))s hard=$((t4-t3))s $(date '+%H:%M:%S') | $burn_out" | tee -a "$PLOG"
dur_src=$(ffprobe -v error -show_entries format=duration -of csv=p=0 input.mp4)
dur_hard=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "${NAME}_硬字幕.mp4")
soft_codecs=$(ffprobe -v error -show_entries stream=codec_name -of csv=p=0 "${NAME}_软字幕.mp4" | tr '\n' ',' )
soft_lang=$(ffprobe -v error -select_streams s:0 -show_entries stream_tags=language -of csv=p=0 "${NAME}_软字幕.mp4")
acodec=$(ffprobe -v error -select_streams a:0 -show_entries stream=codec_name -of csv=p=0 "${NAME}_硬字幕.mp4")
abps=$(ffprobe -v error -select_streams a:0 -show_entries stream=bit_rate -of csv=p=0 "${NAME}_硬字幕.mp4" 2>/dev/null || true)
ffmpeg -hide_banner -loglevel error -y -ss 600 -i "${NAME}_硬字幕.mp4" -frames:v 1 -q:v 2 "工作文件/frame_check_600.jpg" 2>/dev/null || true
echo "VERIFY_V2 $NAME: src=$dur_src hard=$dur_hard soft_codecs=$soft_codecs lang=$soft_lang hard_audio=$acodec/${abps:-?}" | tee -a "$PLOG"
echo "DONE $NAME"
