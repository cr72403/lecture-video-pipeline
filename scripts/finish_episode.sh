#!/bin/bash
# Usage: finish_episode.sh NAME
export PATH="$HOME/.local/bin:$PATH"
SK="$HOME/.config/opencode/skills/lecture-video-subtitles"
OUT="$HOME/Documents/视频字幕"
NAME="$1"
D="$OUT/${NAME}_字幕"
cd "$D" || exit 1
PLOG="$OUT/处理阶段.log"
t0=$(date +%s)
node "$SK/scripts/make_final.mjs" "$NAME" "$NAME" > make.log 2>&1 || { echo "MAKE_FAIL $NAME"; cat make.log; exit 1; }
t1=$(date +%s)
echo "MAKE $NAME: $(tail -1 make.log) (${t1}-${t0}=$((t1-t0))s)" | tee -a "$PLOG"
if ! ffmpeg -hide_banner -loglevel error -y -i input.mp4 -i "$NAME.srt" \
  -c copy -c:s mov_text -metadata:s:s:0 language=chi -metadata:s:s:0 title="简体中文" \
  -movflags +faststart "${NAME}_软字幕.mp4"; then echo "SOFT_FAIL $NAME"; exit 1; fi
t2=$(date +%s)
ffmpeg -hide_banner -loglevel error -y -i input.mp4 -vf "ass=$NAME.ass" \
  -c:v libx264 -preset veryfast -crf 21 -c:a aac -b:a 160k -movflags +faststart \
  "${NAME}_硬字幕.mp4" || { echo "HARD_FAIL $NAME"; exit 1; }
t3=$(date +%s)
echo "BURN $NAME: soft=$((t2-t1))s hard=$((t3-t2))s $(date '+%H:%M:%S')" | tee -a "$PLOG"
dur_src=$(ffprobe -v error -show_entries format=duration -of csv=p=0 input.mp4)
dur_hard=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "${NAME}_硬字幕.mp4")
soft_codecs=$(ffprobe -v error -show_entries stream=codec_name -of csv=p=0 "${NAME}_软字幕.mp4" | tr '\n' ',' )
soft_lang=$(ffprobe -v error -select_streams s:0 -show_entries stream_tags=language -of csv=p=0 "${NAME}_软字幕.mp4")
ffmpeg -hide_banner -loglevel error -y -ss 600 -i "${NAME}_硬字幕.mp4" -frames:v 1 -q:v 2 "工作文件/frame_check_600.jpg" 2>/dev/null || true
echo "VERIFY $NAME: src=$dur_src hard=$dur_hard soft_codecs=$soft_codecs lang=$soft_lang"
echo "DONE $NAME"
