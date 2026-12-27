# V1（第一版）：实际使用的流程、参数与 8 集实测

> 记录时间：2026-12-27。V1 = 本文所写、本次真实跑完 8 集《高等数学（上）》的版本。所有命令、参数、环境变量、输出均来自实际执行，不是设计稿。

## 1. 环境与一次性安装

### 1.1 运行环境（本机）

| 项 | 实际值 |
|---|---|
| 机器 | Apple M4，10 核（4 性能核 + 6 能效核），16 GB，arm64，macOS |
| Node | v26.15.1，便携包解压到 `~/.local/node`，软链到 `~/.local/bin/{node,npm,npx}` |
| nm | `~/.zshenv` 追加 `export PATH="$HOME/.local/bin:$PATH"` |
| ffmpeg / ffprobe | 9.1 静态构建（`https://ffmpeg.martin-riedl.de`，macOS arm64），放在 `~/.local/bin/` |
| 转写引擎 | `sherpa-onnx-node@1.13.8`（`sherpa-onnx-darwin-arm64`）+ SenseVoice int8 + Silero VAD |
| 模型 | `models/sensevoice-onnx/model.int8.onnx`（239,233,841 B）、`tokens.txt`、`models/silero/silero_vad.onnx` |
| skill 安装位置 | `~/.config/opencode/skills/lecture-video-subtitles`（本仓库 `skill/` 是去除模型/依赖后的同源副本） |
| 视频下载 | `yt-dlp 2026.12.12`（universal binary，`~/.local/bin/yt-dlp`）+ 自写 `~/.local/bin/bili-dl` |
| 输出根目录 | `~/Documents/视频字幕` |

> 为什么不用 Homebrew：本机没有 brew，`/usr/local/bin` 不可写，无 Rosetta（`arch -x86_64` 报 Bad CPU type）。所以 Node 与 ffmpeg 都是解压到 `~/.local` 的静态/便携二进制。evermeet.cx 的 ffmpeg 是 x86_64，本机不可用；martin-riedl.de 的 arm64 构建自带 libx264/libx265/libass/libvmaf 等。

### 1.2 安装 skill 与依赖

```sh
# 方式 A：从 skill 包安装到 OpenCode skills 目录（实际做法：解压 tar.gz 后 rsync 到 ~/.config/opencode/skills/）
# 方式 B：用本仓库副本
mkdir -p ~/.config/opencode/skills
cp -R skill ~/.config/opencode/skills/lecture-video-subtitles
SKILL_DIR=~/.config/opencode/skills/lecture-video-subtitles

# 安装 npm 依赖 + 下载模型（默认先 hf-mirror，再 huggingface）
node "$SKILL_DIR/scripts/doctor.mjs" || sh "$SKILL_DIR/scripts/setup.sh"
node "$SKILL_DIR/scripts/doctor.mjs"   # 6 项全绿
```

`setup.sh` 内部：

- `npm install --no-audit --no-fund --loglevel=error`（装 `sherpa-onnx-node@1.13.8`）
- `curl` 下载 `model.int8.onnx`、`tokens.txt`、`silero_vad.onnx` 到 `skill/models/`，使用固定 revision：
  - `SV_REPO=csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17`，`SV_REV=2365baeacb507f821a0c8120fcee3d484dba7a07`
  - `VAD_REPO=csukuangfj/vad`，`VAD_REV=fba88cd2e921609e7675c3aaf51e0b9b295da4bc`
- 实测下载 228 MB 约 21 分钟（单连接约 190 KB/s）。

### 1.3 B 站下载（本仓库附带脚本）

- `scripts/bili-dl` 安装到 `~/.local/bin/bili-dl`：
  - 用 `yt-dlp --cookies-from-browser edge` 读取 Edge 登录态（实测直接读出 345 条 cookie，无弹窗；失败时可手动导出 cookies.txt）。
  - 格式：`-f "bv*[height<=1080]+ba/b[height<=1080]/b" -S "res:1080,vcodec:avc1,acodec:aac" --merge-output-format mp4`
  - 合集：命名 `%(playlist_index)02d_%(title)s.%(ext)s`，保存到 `~/Documents/视频字幕/下载/<合集名>/`，每轮刷新 `index.md`（文件、时长、大小）。
  - 环境变量：`BILI_DL_DIR`（默认 `~/Documents/视频字幕/下载`）、`BILI_DL_BROWSER`（默认 `edge`）。
- 本次实测：`BV1J81hBPER4` 8 个分 P 全部下载成功，均为 1620×1080 H.264 + AAC，共约 495 MB。

### 1.4 监测脚本（本仓库附带）

`scripts/video-monitor` 安装到 `~/.local/bin/video-monitor`：

```sh
video-monitor start 高数上8集      # 每 10 秒写入 ~/Documents/视频字幕/监测记录/<时间>_<标签>.log
video-monitor mark "某阶段说明"
video-monitor status | report | latest
video-monitor stop
```

记录字段：时间、load 1/5/15、`pmset -g therm` CPU 限速、`pmset -g batt` 电源/电量、内存、CPU 前 3 进程。

---

## 2. 单集流程（V1 实际命令与参数）

记 `SKILL_DIR=~/.config/opencode/skills/lecture-video-subtitles`，工作目录 `D="$OUT_ROOT/${NAME}_字幕"`（`OUT_ROOT=~/Documents/视频字幕`），`NAME` 例如 `高数上_p01_极限与连续`。**所有 skill 脚本必须 `cd "$D"` 后用绝对路径运行**，不要复制脚本到工作目录。

```sh
mkdir -p "$D/工作文件"
cp "/path/to/source.mp4" "$D/input.mp4"
cd "$D"

# 2) 抽音频（16k 单声道 PCM）
ffmpeg -hide_banner -loglevel error -y -i input.mp4 -vn -ac 1 -ar 16000 -c:a pcm_s16le audio16k.wav

# 3) 转写：SenseVoice int8 + Silero VAD（默认 SEG=18，THREADS=min(10, 核数)=10，provider=cpu）
node "$SKILL_DIR/scripts/transcribe.mjs" > asr.log 2>&1
tail -1 asr.log   # done: N segs, speech X min, wall Y s

# 4) 切分字幕
node "$SKILL_DIR/scripts/build_srt.mjs"     # 输出 cues.json + transcript.txt

# 5) 按 200 行分块，格式 "全局id|text"
node -e '
const fs=require("fs");const cues=JSON.parse(fs.readFileSync("cues.json","utf8"));
const PER=200;fs.mkdirSync("chunks",{recursive:true});fs.mkdirSync("fixed",{recursive:true});
let n=0;for(let i=0;i<cues.length;i+=PER){n++;fs.writeFileSync(`chunks/chunk${n}.txt`,
 cues.slice(i,i+PER).map((c,j)=>`${i+j+1}|${c.text}`).join("\n")+"\n");}
console.log("cues",cues.length,"chunks",n);'

# 6) subagent 校对 → fixed/chunkN.txt（最多同时 8 个，提示词见 references/proofreading.md）
#    校验：
node /path/to/validate_fixed.js   # 输出 OK chunks=... lines=... changed=...

# 7) 合并 + 重切分 + 生成 SRT/ASS/全文
node "$SKILL_DIR/scripts/make_final.mjs" "$NAME" "$NAME" > make.log 2>&1
# 输出 make.log 末行应含 badPunct:0

# 8) 软字幕封装（字幕轨 mov_text + chi）
ffmpeg -hide_banner -loglevel error -y -i input.mp4 -i "$NAME.srt" \
  -c copy -c:s mov_text -metadata:s:s:0 language=chi -metadata:s:s:0 title="简体中文" \
  -movflags +faststart "${NAME}_软字幕.mp4"

# 9) 硬字幕烧录（V1 参数：libx264 veryfast crf21 + AAC 160k）
ffmpeg -hide_banner -loglevel error -y -i input.mp4 -vf "ass=$NAME.ass" \
  -c:v libx264 -preset veryfast -crf 21 -c:a aac -b:a 160k -movflags +faststart \
  "${NAME}_硬字幕.mp4"

# 10) 核验
ffprobe -v error -show_entries format=duration -of csv=p=0 input.mp4
ffprobe -v error -show_entries format=duration -of csv=p=0 "${NAME}_硬字幕.mp4"
ffprobe -v error -show_entries stream=codec_name -of csv=p=0 "${NAME}_软字幕.mp4"
ffprobe -v error -select_streams s:0 -show_entries stream_tags=language -of csv=p=0 "${NAME}_软字幕.mp4"
ffmpeg -hide_banner -loglevel error -y -ss 600 -i "${NAME}_硬字幕.mp4" -frames:v 1 -q:v 2 工作文件/frame_check_600.jpg

# 11) 讲解笔记（另起 subagent 写 讲解笔记.md + 工作文件/kf_*.jpg 关键帧；模板 references/notes-template.md）
# 12) 中间产物收进 工作文件/，根目录只留 6 个交付物
mv input.mp4 audio16k.wav segments.json cues.json fixed_all.json items_final.json \
   chunks fixed asr.log transcript.txt make.log 工作文件/ 2>/dev/null || true
```

### V1 用到的脚本（本仓库 `scripts/`）

| 脚本 | 作用 |
|---|---|
| `skill/scripts/transcribe.mjs` | SenseVoice int8 + Silero VAD，`THREADS=min(10, CPU核数)`，`SEG=18`，`provider='cpu'`，写 `segments.json` |
| `skill/scripts/build_srt.mjs` | 切分 cues（单条 ≤21 字、≤7s）→ `cues.json` + `transcript.txt` |
| `skill/scripts/make_final.mjs` | 合并 fixed、修断词/碎行、重切分 → `<标题>.srt`、`.ass`、`转写全文_校对版.txt`；校验行号/行数，输出 `badPunct` |
| `scripts/validate_fixed.js` | 校对前校验：每块行数/全局 id 连续，统计 changed |
| `scripts/finish_episode.sh` | 单集封装一条龙：make_final → 软字幕 → 硬字幕 → ffprobe 校验 → 抽帧，日志写 `处理阶段.log` |
| `scripts/video-monitor` | 资源监测 |
| `scripts/bili-dl` | B 站下载 |

`finish_episode.sh` 的日志格式（本次实际输出）：
`MAKE ...` / `BURN $NAME: soft=Ns hard=Ns HH:MM:SS` / `VERIFY $NAME: src=... hard=... soft_codecs=... lang=chi` / `DONE $NAME`，追加到 `~/Documents/视频字幕/处理阶段.log`。

### 批量编排（V1 实际做法）

1. Phase A（一个临时 bash 脚本）：对 8 集顺序执行抽音频 → `transcribe.mjs`（记 `TRANSCRIBE` 行到 `处理阶段.log`）→ `build_srt.mjs` → 切 200 行/块。
2. 校对：所有集的所有 chunk 用 subagent 校对，**最多 8 个并发**；每块提示词含本集专属术语表（高数概念、`lim`、`∫`、`x→0`、`e^x`、`x²`、`√`、`ln|x|`、`+C` 等），要求写 `fixed/chunkN.txt` 并且只回复 `chunkN done <改动行数>`。
3. 某集所有 fixed 到齐后 `node scripts/validate_fixed.js`，通过后后台跑 `finish_episode.sh <NAME>`。
4. 某集字幕封装完成后派 subagent 写讲解笔记（先读 `转写全文_校对版.txt`，再抽 10–26 张关键帧看板书，模板 6 节：元信息 / 一句话骨架 / 时间轴 / 分节讲解 / 失分点清单 / 文件用法；例题必须自己验算答案）。
5. 笔记完成后移动中间产物到 `工作文件/`，根目录核对 6 个交付物。
6. 监测：`video-monitor start 高数上8集` 全程运行，结束时 `mark` + `stop`。

### 环境变量（skill 支持）

| 变量 | 默认 | 说明 |
|---|---|---|
| `SENSEVOICE_MODEL_DIR` | `<skill>/models` | 模型目录（含 `sensevoice-onnx/`、`silero/`） |
| `HF_ENDPOINT` / `HF_ENDPOINT_MIRROR` | `huggingface.co` / `hf-mirror.com` | 下载源 |
| `SEG` | 18 | VAD 最长段秒数 |
| `THREADS` | `min(10, CPU 核数)` → M4 上 10 | 推理线程数 |
| `ASS_FONT` | macOS `PingFang SC` / Linux `Noto Sans CJK SC` | ASS 字幕字体 |
| `OUT_ROOT` | macOS `~/Documents/视频字幕`（Linux 有 `~/公共` 则用之） | 输出根目录 |
| `SENSEVOICE_LANG` | `zh` | 识别语言 |

（`transcribe.mjs` 里 `provider: 'cpu'` 是写死的；V1 没有 GPU/NPU 路径。）

---

## 3. V1 的 8 集实测结果

完整表见 `docs/retrospective.md` 第 1 节；摘要：

- 8 集总时长 4h25m44s，语音约 4h01m；转写总计 280 s（单集 27–41 s，52.9–64.2x）；硬字幕烧录总计 626 s（单集 63–89 s，19.3–27.8x）；软字幕 0–1 s/集；make_final <1 s/集。
- 校对后终 cue 7146 条；41 个 chunk 中 3699/7337 行被改动（50.4%）；全部集 `badPunct=0`。
- 硬字幕 MP4 571 MB、软字幕 MP4 491 MB；每集目录 6 个交付物 + `工作文件/`。
- 端到端墙钟 31 分 09 秒（20:09:30–20:40:39）；纯字幕完成 27 分 14 秒。
- 监测：批处理段 136 个采样，load1 avg 10.45 / max 22.21；ffmpeg 61 个采样平均 723.2% CPU / 最高 834.7%；限速全程 100%；`mediaanalysisd` 37 个采样平均 98.5%。
- 校验：软字幕 `h264,aac,mov_text`、`lang=chi`；硬字幕与源片时长一致（如 p01 src=hard=2312.967 s、p06 src=hard=1877.267 s、p08 src=hard=1427.844 s）；抽帧检查字幕底部居中、不挡板书。

## 4. V1 的已知问题

1. **转写默认 10 线程**：M4 4P+6E 上把 E 核拖进同步屏障，300 s 样本 50.8x，慢于 4 线程的 76.0x；且转写与烧录同时跑会抢 CPU。
2. **校对是墙钟瓶颈**：41 块 × subagent、上限 8，约 6 波；Phase A 先串行转写完全部 8 集才开始派校对，CPU 空等 LLM 的时间多。
3. **硬字幕音频重编码**：源 AAC 86 kbps 被重编码成约 151 kbps，浪费 CPU/体积。
4. **首次模型下载慢**：`setup.sh` 单连接无续传，228 MB 用了 21 分钟；`npm install` 与下载串行。
5. **无 GPU/NPU 路径**：V1 明确只用 CPU（实测 CoreML 无收益，见 V2）。
6. **字体告警**：libass 报 `PingFangUI.ttc` 打不开，quirks：抽帧正常但依赖系统 fallback。
7. **环境非标准**：没有 brew，依赖 `~/.local` 手动安装与 `~/.zshenv` PATH；新机器需重做。
8. **监测 report 统计粗糙**：`video-monitor report` 对进程字段用 `$5 ~ /node|ffmpeg/` 判断常漏计（本次 `node/ffmpeg 活跃 0 次`），详细统计需用日志脚本另行汇总。
