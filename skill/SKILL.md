---
name: lecture-video-subtitles
description: 给本地讲课视频（B 站录屏、网课、讲座）批量生成中文字幕和讲解笔记：本地语音识别转写 → 分块 AI 校对 → 切分字幕 → SRT/ASS → 封装软字幕与烧录硬字幕 → 抽帧核对板书 → 写讲解笔记。macOS / Linux 通用（Apple Silicon、Intel），也可在 Windows 的 Git Bash/WSL 下用；当用户说"给这个视频配字幕""把这个视频讲解一下""做字幕+笔记""重复上次的字幕操作"并给出 mp4 路径时使用。
---

# 讲课视频字幕 + 讲解笔记流水线（macOS / Linux）

把一段讲课视频做成 6 个交付物：硬字幕 MP4、软字幕 MP4、SRT、ASS、校对后全文、讲解笔记。
全程本地（SenseVoice + Silero VAD，sherpa-onnx），不依赖联网 API；1 小时视频约 3 分钟转写、2–3 分钟烧录。

`SKILL_DIR` = 本 SKILL.md 所在目录（skill 工具给出的 base directory）。
所有 `<SKILL_DIR>/scripts/*.mjs` 都要**在工作目录 `$D` 下用绝对路径运行**，不要复制到工作目录——脚本按当前目录读写 `audio16k.wav`、`segments.json` 等文件，并靠自身位置解析 `node_modules` 与 `models`。

## 0. 一次性准备（新机器 / 首次）

```sh
node "$SKILL_DIR/scripts/doctor.mjs" || sh "$SKILL_DIR/scripts/setup.sh"
```

- `setup.sh`：在 skill 目录 `npm install`（`sherpa-onnx-node@1.13.8`，npm 会自动装本机平台的原生包：`darwin-arm64` / `darwin-x64` / `linux-x64` / `linux-arm64`），并把模型下载到 `$SKILL_DIR/models`：`sensevoice-onnx/{model.int8.onnx(≈240MB),tokens.txt}`、`silero/silero_vad.onnx`。默认先走 `hf-mirror.com`，失败再试 HuggingFace；可设 `HF_ENDPOINT` 强制主源。
- 需要 **node ≥ 18** 和 **ffmpeg/ffprobe**（macOS：`brew install node ffmpeg`；Linux：apt/dnf）。setup 不会自动装 ffmpeg，doctor 会报出来。
- 压缩包全量安装（mac 上从零开始）：`tar xzf lecture-video-subtitles-skill.tar.gz && sh lecture-video-subtitles/install.sh` → 拷到 `~/.agents/skills/lecture-video-subtitles` 并跑 setup。别的 harness 用 `SKILLS_DIR=/path sh install.sh`。
- 可用环境变量：`SENSEVOICE_MODEL_DIR`（模型目录，含 `sensevoice-onnx/`、`silero/`）、`HF_ENDPOINT` / `HF_ENDPOINT_MIRROR`（下载源）、`SEG`（VAD 段长，默认 18s）、`THREADS`（默认 min(10, CPU核数)）、`ASS_FONT`（默认 macOS `PingFang SC` / Linux `Noto Sans CJK SC`）、`OUT_ROOT`（输出根目录）。

## 1. 建工作目录

```sh
NAME="视频标题"                      # 用于文件名（可保留中文，避免 / 与冒号）
if [ -d "$HOME/公共" ]; then OUT_ROOT="${OUT_ROOT:-$HOME/公共}"; else OUT_ROOT="${OUT_ROOT:-$HOME/Documents/视频字幕}"; fi
D="$OUT_ROOT/${NAME}_字幕"
mkdir -p "$D/工作文件"
cp "/path/to/source.mp4" "$D/input.mp4"
cd "$D"
```

- macOS 默认输出到 `~/Documents/视频字幕/`；Linux 若存在 `~/公共` 则用它。均可被 `OUT_ROOT` 覆盖。
- 中间产物最后都移进 `工作文件/`，根目录只留 6 个交付物。

## 2. 抽音频

```sh
ffmpeg -hide_banner -loglevel error -y -i input.mp4 -vn -ac 1 -ar 16000 -c:a pcm_s16le audio16k.wav
```

## 3. 转写（SenseVoice + VAD）

```sh
node "$SKILL_DIR/scripts/transcribe.mjs" > asr.log 2>&1
tail -1 asr.log        # done: N segs, speech X min, wall Y s
```

产出 `segments.json`（每段带 token 级时间戳）。多视频可并行跑；日志里会打印实际用的 sherpa 版本与模型目录。若报 WAV 格式错，按第 2 步重新生成（必须单声道 16k PCM）。

## 4. 切分字幕

```sh
node "$SKILL_DIR/scripts/build_srt.mjs"     # 输出 cues.json + transcript.txt
```

- 规则：按标点切、单条 ≤ 21 字、时长 ≤ 7 秒、长静音处断开。
- 检查输出：`cues` 条数 ≈ 每分钟 25–30 条；`max` 不应超过 26。

## 5. 分块 + 并行校对（关键质量步骤）

```sh
node -e '
const fs=require("fs");const cues=JSON.parse(fs.readFileSync("cues.json","utf8"));
const PER=200;fs.mkdirSync("chunks",{recursive:true});fs.mkdirSync("fixed",{recursive:true});
let n=0;for(let i=0;i<cues.length;i+=PER){n++;fs.writeFileSync(`chunks/chunk${n}.txt`,
 cues.slice(i,i+PER).map((c,j)=>`${i+j+1}|${c.text}`).join("\n")+"\n");}
console.log("cues",cues.length,"chunks",n);'
```

用 subagent 并行校对，**同时最多 8 个**（超过会报 `subagent limit reached`，分批派发）。提示词模板见 `references/proofreading.md`，要点：每块 150–200 行、提示词里写本视频专属术语表、子代理只回一行 `chunkN done <改动行数>`、结果落盘到 `fixed/chunkN.txt`。主上下文只收一行状态。

没有 subagent 能力时：主代理自己逐块校对并写入 `fixed/chunkN.txt`（或按参考文件里的降级方案）。

## 6. 合并、重切分、生成成品

```sh
node "$SKILL_DIR/scripts/make_final.mjs" "视频标题" "视频标题"
```

一次完成：合并 `fixed/chunk*.txt`（校验行数/序号必须完全一致）→ 把下一行开头的 1–4 字碎片并回上一行、整句跨行合并（消除"…函数的形 / 式，告诉我们"这类断词）→ 删纯标点条目、句首标点并回上一条 → 输出 `标题.srt`、`标题.ass`、`转写全文_校对版.txt`。输出里 `badPunct` 必须为 0；`cues` 比切分时少 2%–5% 属正常。
ASS 字体自动适配：macOS 用 `PingFang SC`，Linux 用 `Noto Sans CJK SC`，PlayRes 1620x1080、54px、MarginV 46。

## 7. 封装软字幕 + 烧录硬字幕

```sh
ffmpeg -hide_banner -loglevel error -y -i input.mp4 -i "标题.srt" \
  -c copy -c:s mov_text -metadata:s:s:0 language=chi -metadata:s:s:0 title="简体中文" \
  -movflags +faststart "${NAME}_软字幕.mp4"

ffmpeg -hide_banner -loglevel error -y -i input.mp4 -vf "ass=标题.ass" \
  -c:v libx264 -preset veryfast -crf 21 -c:a aac -b:a 160k -movflags +faststart \
  "${NAME}_硬字幕.mp4"
```

- 烧录约 20–25 倍实时（1 小时视频约 2.5 分钟；Intel 机器略慢），可后台跑。
- 源片是 AV1 时解码较慢且不能 `-c:v copy`（滤镜需要重编码）。
- `ass=标题.ass` 里文件名含空格/特殊字符时用 `-vf "ass=文件名"` 并引号包好；含冒号等需转义，必要时先改成简单名。

## 8. 核验

```sh
ffprobe -v error -show_entries format=duration -of csv=p=0 "${NAME}_硬字幕.mp4"   # 与原片一致
ffprobe -v error -show_entries stream=codec_name -of csv=p=0 "${NAME}_软字幕.mp4" # 应有 mov_text
ffmpeg -hide_banner -loglevel error -y -ss 600 -i "${NAME}_硬字幕.mp4" -frames:v 1 /tmp/check.png
```

抽帧看字幕是否显示、位置是否挡板书（用 read_image 查看，不要凭感觉）。软字幕必须确认 `mov_text` 轨存在。macOS 下 `/tmp` 可用，或用 `$TMPDIR`。

## 9. 写讲解笔记

先读 `转写全文_校对版.txt` 了解全片结构，再抽关键帧核对板书（把 `$T` 换成实际秒数）：

```sh
for T in 300 900 1500 2100; do ffmpeg -hide_banner -loglevel error -y -ss $T -i input.mp4 \
  -frames:v 1 -vf "scale=1620:1080" -q:v 2 "/tmp/kf_$T.jpg"; done
```

笔记结构见 `references/notes-template.md`（元信息 → 一句话骨架 → 时间轴 → 分节讲概念/公式/例题（原题+答案+一句话解法）→ 失分点清单 → 文件用法）。例题答案必须自己算一遍核对，不要照抄 ASR 文本里的数字。

## 10. 整理与交付

```sh
mkdir -p 工作文件
mv input.mp4 audio16k.wav segments.json cues.json fixed_all.json items_final.json \
   chunks fixed asr.log transcript.txt 工作文件/ 2>/dev/null || true
```

- 不要移动 `$SKILL_DIR` 里的任何文件；skill 目录本身只保留 skill 内容。
- 根目录只留 6 个交付物：`${NAME}_硬字幕.mp4`、`${NAME}_软字幕.mp4`、`标题.srt`、`标题.ass`、`转写全文_校对版.txt`、`讲解笔记.md`。最后用 `present` 交付：硬字幕 MP4 + 讲解笔记（必要时加软字幕 MP4）。

## 参考文件

- `references/proofreading.md` — 子代理校对提示词模板、术语表写法、无 subagent 降级方案
- `references/notes-template.md` — 讲解笔记模板与例题要求
- `references/troubleshooting.md` — 常见问题（ASR 写错、纯标点、断词、macOS 字体/ffmpeg、下载慢、烧录慢等）

## 质量检查清单

- [ ] `segments.json` 语音时长与视频时长相符（差 < 10%）
- [ ] 每条字幕 ≤ 26 字，无纯标点条目，无句首标点
- [ ] `fixed` 块行数与 `chunks` 完全一致，序号连续
- [ ] 硬字幕时长与原片一致，抽 2–3 帧确认字幕在画面上（macOS 字体渲染正常）
- [ ] 软字幕 `mov_text` 轨存在且 `language=chi`
- [ ] 笔记里的例题答案经过手算核对
- [ ] 目录根只剩 6 个交付物
