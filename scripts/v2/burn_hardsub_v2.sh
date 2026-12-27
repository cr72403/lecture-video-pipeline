#!/bin/bash
# V2 参考脚本：硬字幕烧录（音频 -c:a copy；编码器默认 libx264，可切 VideoToolbox）
# 用法：scripts/v2/burn_hardsub_v2.sh <工作目录> <NAME>
#   输入：<工作目录>/<NAME>.ass；视频：<工作目录>/工作文件/input.mp4 或 <工作目录>/input.mp4
#   输出：<工作目录>/<NAME>_硬字幕.mp4（可用 OUT_DIR 覆盖）
# 环境变量：
#   BURN_ENCODER=x264（默认）| vt（h264_videotoolbox）| vt_hevc（hevc_videotoolbox）
#   BURN_CRF=21（x264）；VT_BITRATE=2M（vt）/ VT_Q=60（vt_hevc）
#   OUT_DIR（默认=工作目录）；ASS_FONT（可选，导出给 libass 用）
#   BURN_LOCK_DIR（默认 ${TMPDIR:-/tmp}/lecture-video-pipeline-burn.lock）
# 烧录锁：同一时刻只允许一个硬字幕烧录（两个 ffmpeg 并行会互相抢核，实测掉到 17x）
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
if [ $# -lt 2 ]; then echo "用法: $0 <工作目录> <NAME>" >&2; exit 1; fi
D="$1"; NAME="$2"
ASS="$D/$NAME.ass"
SRC="$D/工作文件/input.mp4"; [ -f "$SRC" ] || SRC="$D/input.mp4"
if [ ! -f "$ASS" ]; then echo "找不到 ASS: $ASS" >&2; exit 1; fi
if [ ! -f "$SRC" ]; then echo "找不到 input.mp4: $SRC" >&2; exit 1; fi
OUT_DIR="${OUT_DIR:-$D}"
mkdir -p "$OUT_DIR"

LOCK="${BURN_LOCK_DIR:-${TMPDIR:-/tmp}/lecture-video-pipeline-burn.lock}"
while ! mkdir "$LOCK" 2>/dev/null; do
  if [ -f "$LOCK/pid" ] && ! kill -0 "$(cat "$LOCK/pid" 2>/dev/null)" 2>/dev/null; then
    rm -rf "$LOCK"; continue
  fi
  echo "另一集硬字幕正在烧录（$LOCK），等待…" >&2
  sleep 2
done
echo $$ > "$LOCK/pid"
trap 'rm -rf "$LOCK"' EXIT INT TERM

OUT="$OUT_DIR/${NAME}_硬字幕.mp4"
ENC="${BURN_ENCODER:-x264}"
case "$ENC" in
  x264)
    ffmpeg -hide_banner -loglevel error -y -i "$SRC" -vf "ass=$ASS" \
      -c:v libx264 -preset veryfast -crf "${BURN_CRF:-21}" -c:a copy -movflags +faststart "$OUT"
    ;;
  vt)
    # 实测在本批静态课件上比 x264 慢且体积大 3–6 倍，仅作低 CPU 占用的可选开关
    ffmpeg -hide_banner -loglevel error -y -i "$SRC" -vf "ass=$ASS" \
      -c:v h264_videotoolbox -profile:v high -b:v "${VT_BITRATE:-2M}" \
      -maxrate "${VT_MAXRATE:-3M}" -bufsize "${VT_BUFSIZE:-6M}" -allow_sw 1 \
      -c:a copy -movflags +faststart "$OUT"
    ;;
  vt_hevc)
    ffmpeg -hide_banner -loglevel error -y -i "$SRC" -vf "ass=$ASS" \
      -c:v hevc_videotoolbox -q:v "${VT_Q:-60}" -allow_sw 1 -tag:v hvc1 \
      -c:a copy -movflags +faststart "$OUT"
    ;;
  *) echo "未知 BURN_ENCODER=$ENC（可选 x264|vt|vt_hevc）" >&2; exit 1 ;;
esac
src_dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$SRC")
out_dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")
vcodec=$(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name -of csv=p=0 "$OUT")
acodec=$(ffprobe -v error -select_streams a:0 -show_entries stream=codec_name -of csv=p=0 "$OUT")
echo "BURN_V2 DONE encoder=$ENC src_dur=$src_dur out_dur=$out_dur vcodec=$vcodec acodec=$acodec out=$OUT"
