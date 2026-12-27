#!/bin/sh
# 把 skill 安装到技能目录并准备依赖/模型（macOS / Linux）
# 用法：sh install.sh
# 可设：SKILLS_DIR（默认 $HOME/.agents/skills）
set -eu
SRC=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
DEST_ROOT="${SKILLS_DIR:-$HOME/.agents/skills}"
DEST="$DEST_ROOT/lecture-video-subtitles"
mkdir -p "$DEST_ROOT"
if [ "$SRC" != "$DEST" ]; then
  mkdir -p "$DEST"
  if command -v rsync >/dev/null 2>&1; then
    # 保留目标已下载的 models 与 node_modules；只同步脚本/文档
    rsync -a --delete --exclude node_modules --exclude models --exclude package-lock.json "$SRC/" "$DEST/"
  else
    (cd "$SRC" && tar cf - --exclude node_modules --exclude models --exclude .git .) | (cd "$DEST" && tar xf -)
  fi
fi
sh "$DEST/scripts/setup.sh"
printf '\n✓ 已安装到: %s\n' "$DEST"
printf '  （若你的 harness 使用别的 skills 目录，可重跑: SKILLS_DIR=/path sh install.sh）\n'
