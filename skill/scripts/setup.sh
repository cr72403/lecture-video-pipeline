#!/bin/sh
# 一次性准备运行环境（macOS / Linux）：npm 依赖 + 模型下载
# 可设环境变量：SENSEVOICE_MODEL_DIR（模型目录）、HF_ENDPOINT（主源，默认 huggingface.co）、
#              HF_ENDPOINT_MIRROR（备用源，默认 hf-mirror.com）
# V2 改进：npm 与三个模型文件并行；有 aria2c 用 16 连接分片，否则 curl -C - 断点续传；
#          下载后用固定大小 + sha256 校验，校验失败自动删除重试。
set -eu
DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$DIR"

say() { printf '%s\n' "$*"; }

if ! command -v node >/dev/null 2>&1; then
  say "✗ 缺少 node (>= 18)。macOS: brew install node"
  exit 1
fi
NODE_MAJOR=$(node -p 'process.versions.node.split(".")[0]')
if [ "$NODE_MAJOR" -lt 18 ]; then
  say "✗ node 版本过低 ($(node -v))，需要 >= 18"
  exit 1
fi

say "[1/3] 并行安装 npm 依赖并检查/下载模型到 ${SENSEVOICE_MODEL_DIR:-$DIR/models} …"
MODEL_DIR="${SENSEVOICE_MODEL_DIR:-$DIR/models}"
HF="${HF_ENDPOINT:-https://huggingface.co}"
MIRROR="${HF_ENDPOINT_MIRROR:-https://hf-mirror.com}"
SV_REPO="csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
SV_REV="2365baeacb507f821a0c8120fcee3d484dba7a07"
VAD_REPO="csukuangfj/vad"
VAD_REV="fba88cd2e921609e7675c3aaf51e0b9b295da4bc"
mkdir -p "$MODEL_DIR/sensevoice-onnx" "$MODEL_DIR/silero"

sha256_of() {
  if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | awk '{print $1}'
  else sha256sum "$1" | awk '{print $1}'; fi
}

download_range() { # url out（支持断点续传；有 aria2c 时走多连接）
  url="$1"; out="$2"
  if command -v aria2c >/dev/null 2>&1; then
    d=$(dirname "$out"); b=$(basename "$out")
    if aria2c -x16 -s16 -k1M --continue=true --file-allocation=none --allow-overwrite=true \
      --auto-file-renaming=false --connect-timeout=10 --timeout=30 --retry-wait=2 --max-tries=2 \
      -d "$d" -o "$b" "$url" >/dev/null 2>&1; then return 0; fi
    rm -f "$out"
  fi
  if curl -fL -C - --connect-timeout 8 --speed-time 30 --speed-limit 10000 --retry 2 --retry-delay 2 \
    -o "$out" "$url"; then return 0; fi
  rm -f "$out"
  curl -fL --connect-timeout 8 --speed-time 30 --speed-limit 10000 --retry 2 --retry-delay 2 \
    -o "$out" "$url"
}

fetch_asset() { # repo rev file dest size sha256
  repo="$1"; rev="$2"; file="$3"; dest="$4"; size="$5"; sha="$6"
  if [ -s "$dest" ] && [ "$(wc -c < "$dest" | tr -d ' ')" = "$size" ] && [ "$(sha256_of "$dest")" = "$sha" ]; then
    say "  ✓ 已存在 $file"; return 0
  fi
  mkdir -p "$(dirname -- "$dest")"
  tmp="$dest.part"
  if [ -s "$tmp" ] && [ "$(wc -c < "$tmp" | tr -d ' ')" -gt "$size" ]; then rm -f "$tmp"; fi
  if [ -n "${HF_ENDPOINT:-}" ]; then order="$HF $MIRROR"; else order="$MIRROR $HF"; fi
  for base in $order; do
    say "  下载 $file ← $base"
    if download_range "$base/$repo/resolve/$rev/$file" "$tmp"; then
      if [ "$(wc -c < "$tmp" | tr -d ' ')" = "$size" ] && [ "$(sha256_of "$tmp")" = "$sha" ]; then
        mv "$tmp" "$dest"; say "  ✓ $file"; return 0
      fi
      say "  ✗ $file 大小或 sha256 不匹配，删除重试"
      rm -f "$tmp"
    fi
  done
  say "✗ 下载失败: $repo/$file"
  return 1
}

npm install --no-audit --no-fund --loglevel=error &
NPM_PID=$!
fetch_asset "$SV_REPO" "$SV_REV" "model.int8.onnx" "$MODEL_DIR/sensevoice-onnx/model.int8.onnx" \
  239233841 "c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51" &
P_MODEL=$!
fetch_asset "$SV_REPO" "$SV_REV" "tokens.txt" "$MODEL_DIR/sensevoice-onnx/tokens.txt" \
  315894 "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc" &
P_TOK=$!
fetch_asset "$VAD_REPO" "$VAD_REV" "silero_vad.onnx" "$MODEL_DIR/silero/silero_vad.onnx" \
  1807522 "a35ebf52fd3ce5f1469b2a36158dba761bc47b973ea3382b3186ca15b1f5af28" &
P_VAD=$!

rc=0
wait "$P_MODEL" || rc=1
wait "$P_TOK" || rc=1
wait "$P_VAD" || rc=1
wait "$NPM_PID" || rc=1
if [ "$rc" -ne 0 ]; then say "✗ 依赖或模型准备失败"; exit 1; fi

say "[3/3] 环境自检（缺 ffmpeg 时 macOS 执行 brew install ffmpeg）…"
# 让 doctor 看到本次的模型目录
if [ -n "${SENSEVOICE_MODEL_DIR:-}" ]; then export SENSEVOICE_MODEL_DIR; fi
exec node "$DIR/scripts/doctor.mjs"
