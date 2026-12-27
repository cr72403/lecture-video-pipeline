# Linux 复现与性能对比指南（lecture-video-pipeline V1/V2）

> 给 Linux 上的 agent / 人直接阅读执行。目标：在另一台 Linux 机器上用**同样的视频、同样的模型/参数**复现 V1 本地流水线，并可选测 V2 配置，和 macOS（Apple M4）基线做性能对比。

## 0. 任务摘要（一句话）

克隆 https://github.com/cr72403/lecture-video-pipeline ，装好 Node + ffmpeg + skill 依赖/模型，把 8 个《高等数学（上）》视频放进同一目录，运行仓库里的 `scripts/benchmark-linux.sh`，记录每集耗时/CPU/产物并对照本文件的 macOS 基线填写报告。

## 1. macOS 基线（Apple M4 10 核 4P+6E / 16GB，macOS arm64，Node v26.15.1，ffmpeg 9.1，sherpa-onnx-node 1.13.8，SenseVoice int8 + Silero VAD）

### V1：高数上 8 集（原始记录，本地阶段）

来源视频：B站合集 `BV1J81hBPER4`（8 个 mp4，1620×1080@30fps，h264+aac，总时长 4h25m41s ≈ 15941s）。在 Mac 上的目录：`~/Documents/视频字幕/下载/《高等数学（上）》3小时速成课！！！/`；原始日志：`~/Documents/视频字幕/处理阶段.log`、`~/Documents/视频字幕/监测记录/20261227-201718_高数上8集.log`。
性能基准脚本在 `scripts/benchmark-linux.sh`；V1 原始流程见 `docs/V1-current.md`、`docs/retrospective.md`。

| 集 | 视频时长 | 转写耗时 (THREADS=10) | 转写倍速 | 硬字幕烧录 | 字幕块数 | 最终 cue |
|---|---|---|---|---|---|---|
| p01 极限与连续 | 38:32 | 36 s | 64.2x | 85 s | 6 | 1030 |
| p02 导数与函数性质 | 35:14 | 38 s | 55.6x | 76 s | 5 | 956 |
| p03 不定积分上 | 28:38 | 29 s | 59.2x | 63 s | 5 | 786 |
| p04 不定积分下 | 36:17 | 41 s | 53.1x | 80 s | 5 | 959 |
| p05 定积分上 | 36:00 | 37 s | 58.4x | 89 s | 6 | 978 |
| p06 定积分下 | 31:17 | 35 s | 53.6x | 76 s | 5 | 848 |
| p07 微分方程 | 35:56 | 37 s | 58.3x | 83 s | 5 | 964 |
| p08 中值定理 | 23:47 | 27 s | 52.9x | 74 s | 4 | 625 |
| **合计** | **4h25m41s** | **280 s（56.9x）** | — | **626 s（25.5x）** | **41** | **7146** |

- 本地计算合计约 910s（15m10s）；含人工/LLM 校对等待的整批墙钟 31m09s（字幕成片 27m14s）。
- 监测：load1 平均 10.45 / 峰值 22.21，全程未限速；ffmpeg 平均约 723% CPU（峰值 835%）。
- 转写参数（V1 原始）：`THREADS=min(10, CPU核数)`（M4=10）、`SEG=18`、SenseVoice int8 + Silero VAD；硬字幕：`libx264 -preset veryfast -crf 21 -c:a aac -b:a 160k -movflags +faststart`。
- 注意：仓库当前的 `skill/scripts/transcribe.mjs` 默认值已改为 V2 的 `min(4, 核数)`；复现 V1 必须显式设 `THREADS`（见下）。

### V2：大学物理 9 集（选测，参考对照）

视频合集 `BV19oCNYHE9B`，9 集，总时长 5h03m08s（18188s），45 个校对块，最终 7954 cue：
- 2 进程并行 ASR（每进程 `THREADS=4`）总墙钟 215s（聚合 84.6x，相对 V1 56.9x）；单进程 T=4 比 T=10 快约 20–35%。
- 硬字幕总烧录 850s，平均 21.4x（9 集中两集同时烧录互相抢占，单跑 26–28x；**同时只跑一个硬字幕烧录**）；音频 `-c:a copy`（源 AAC 约 87–122 kbps，避免重编码成 160k）。
- 墙钟：下载 124s + 抽音频 40s + ASR 215s + build/chunks 47s + 校对等待（LLM，机器无关）+ 笔记；本地能力对比请看各阶段时间。
- V2 脚本：`scripts/v2/run_asr_parallel.sh`、`scripts/v2/burn_hardsub_v2.sh`、`scripts/v2/finish_episode_v2.sh`；详见仓库 `docs/V2-improved.md` 与 `docs/V2-verification-daxuewuli.md`。

## 2. Linux 环境准备

以 Ubuntu/Debian 为例（其他发行版换包管理器即可）：

```bash
sudo apt-get update
sudo apt-get install -y git curl ca-certificates python3 ffmpeg time
# Node >= 18（推荐 20/22 LTS；Mac 基线是 v26.15.1）
node -v || (curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - && sudo apt-get install -y nodejs)
ffmpeg -version | head -1
ffmpeg -hide_banner -filters | grep -w ass        # 必须有 ass 滤镜
ffmpeg -hide_banner -encoders | grep libx264      # 必须有 libx264
```

记录环境（写进结果目录 `env.txt`）：CPU 型号/物理核与逻辑核、内存、内核、发行版、Node/npm/ffmpeg/ffprobe 版本、CPU governor、是否插电/电池、是否容器/虚拟机、`sensors` 温度/是否降频（若有）。基准时关闭其他重负载任务，同一台机同一时间只跑一个基准任务。

```bash
git clone https://github.com/cr72403/lecture-video-pipeline.git
cd lecture-video-pipeline

# 安装 skill 依赖 + 模型（模型约 230MB，不进 git；setup.sh 会并行下载、续传并校验 sha256）
cd skill
npm install --no-audit --no-fund
sh scripts/setup.sh
node scripts/doctor.mjs      # 应显示检查通过（缺 ffmpeg 等会报出）

cd ..
# 可选：快速验证 ASR 能跑（用自带示例或任意短 mp4 抽 16k wav）
```

如果 Linux 上无法访问 `hf-mirror.com` 或 huggingface，可设 `HF_ENDPOINT=https://huggingface.co` 或 `HF_ENDPOINT_MIRROR=...`；模型版本/期望 sha256 见 `skill/scripts/setup.sh`。

## 3. 准备同一批视频

**强烈建议直接从 Mac 复制原始下载的 8 个 mp4**（避免 B 站重新下载/转码差异；两机必须同一批文件）。Linux 上目录例：`~/videos/gaoshu-v1/`，应包含 8 个 mp4，时长分别约：
`38:32, 35:14, 28:38, 36:17, 36:00, 31:17, 35:56, 23:47`，分辨率均为 1620×1080@30fps，视频 h264 + 音频 aac。

若需重新下载：仓库根有 `scripts/bili-dl`（需 Node + yt-dlp，B 站 1080p 需登录 cookies；Mac 当时用 Edge cookies）。也可自行用 yt-dlp 下载同合集；但为了公平，优先复制同一批文件。
快速核对（Linux）：

```bash
for f in ~/videos/gaoshu-v1/*.mp4; do
  ffprobe -v error -select_streams v:0 -show_entries stream=width,height,r_frame_rate,codec_name -of csv=p=0 "$f" | tr '\n' ' '
  ffprobe -v error -show_entries format=duration -of csv=p=0 "$f"
done
```

## 4. 一键本地基准脚本

仓库新增 `scripts/benchmark-linux.sh`：

```bash
bash scripts/benchmark-linux.sh ~/videos/gaoshu-v1 ~/bench-out
```

脚本会对每个 mp4（按文件名排序）执行并计时，写入 `~/bench-out/results.csv` 与每集子目录：
1. 抽音频：`ffmpeg -vn -ac 1 -ar 16000 -c:a pcm_s16le audio16k.wav`（wall/user/sys）
2. **V1 ASR**：`THREADS=min(10,nproc) node "$SKILL/scripts/transcribe.mjs"`（如 M4 为 10；输出 `asr_t10.log`、`seg_t10.json`）
3. **V2 ASR**：`THREADS=4 node "$SKILL/scripts/transcribe.mjs"`（输出 `asr_t4.log`、`seg_t4.json`；这是额外对照，不做也行）
4. `build_srt.mjs` 生成 `cues.json`
5. 用**未校对的原始 cues** 生成 chunks 并复制到 `fixed/`（仅为了让 `make_final.mjs` 产出 `NAME.ass` 来测烧录；此 ASS 非成品，不用于质量对比），计时 `make_final.mjs`
6. **V1 硬字幕烧录**：libx264 veryfast crf21 + `-c:a aac -b:a 160k`
7. **V2 硬字幕烧录**：同视频参数 + `-c:a copy`
8. 记录产物大小、ffprobe 时长/codec；失败会记 `FAIL` 后继续下一集。

> 说明：脚本不做 LLM 校对、不下载模型，也不测笔记生成（这些依赖外部模型/网络，不是本机 CPU 性能）。`/usr/bin/time` 在脚本中用来采集 wall/user/sys/maxrss。

## 5. 手动分步（若要逐项核对或脚本不适配时）

对每一集（设 `D=$(mktemp -d)`，`ln -s /path/to/ep.mp4 $D/input.mp4`，`cd $D`，`SKILL=/path/to/lecture-video-pipeline/skill`）：

```bash
# 1) 抽音频
/usr/bin/time -f 'audio wall=%e user=%U sys=%S maxrss=%M' \
  ffmpeg -hide_banner -loglevel error -y -i input.mp4 -vn -ac 1 -ar 16000 -c:a pcm_s16le audio16k.wav

# 2) V1 转写（显式复现 V1 的线程数）
V1_THREADS=$(( $(nproc) < 10 ? $(nproc) : 10 ))
/usr/bin/time -f 'asr_v1 wall=%e user=%U sys=%S maxrss=%M' \
  env THREADS=$V1_THREADS node "$SKILL/scripts/transcribe.mjs" > asr_v1.log 2>&1
cp segments.json seg_v1.json
# V2 对照
/usr/bin/time -f 'asr_v2 wall=%e user=%U sys=%S maxrss=%M' \
  env THREADS=4 node "$SKILL/scripts/transcribe.mjs" > asr_v2.log 2>&1
cp segments.json seg_v2.json
cmp -s seg_v1.json seg_v2.json && echo "segments identical"   # 应一致；仅耗时不同

# 3) 切分
/usr/bin/time -f 'build_srt wall=%e' node "$SKILL/scripts/build_srt.mjs"

# 4) 生成未校对 chunks/fixed + ASS（只为测烧录）
node -e '
const fs=require("fs");const cues=JSON.parse(fs.readFileSync("cues.json","utf8"));
const PER=200;fs.mkdirSync("chunks",{recursive:true});fs.mkdirSync("fixed",{recursive:true});
let n=0;for(let i=0;i<cues.length;i+=PER){n++;const s=cues.slice(i,i+PER).map((c,j)=>`${i+j+1}|${c.text}`).join("\n")+"\n";
fs.writeFileSync(`chunks/chunk${n}.txt`,s);fs.writeFileSync(`fixed/chunk${n}.txt`,s);}
console.log("cues",cues.length,"chunks",n);'
node "$SKILL/scripts/make_final.mjs" ep ep

# 5) V1 硬字幕（重编码音频）
/usr/bin/time -f 'burn_v1 wall=%e user=%U sys=%S' \
  ffmpeg -hide_banner -loglevel error -y -i input.mp4 -vf "ass=ep.ass" \
  -c:v libx264 -preset veryfast -crf 21 -c:a aac -b:a 160k -movflags +faststart ep_v1_hard.mp4
# 6) V2 硬字幕（音频 copy）
/usr/bin/time -f 'burn_v2 wall=%e user=%U sys=%S' \
  ffmpeg -hide_banner -loglevel error -y -i input.mp4 -vf "ass=ep.ass" \
  -c:v libx264 -preset veryfast -crf 21 -c:a copy -movflags +faststart ep_v2_hard.mp4

ffprobe -v error -show_entries format=duration,size -of default=nw=1 ep_v1_hard.mp4
ffprobe -v error -show_entries format=duration,size -of default=nw=1 ep_v2_hard.mp4
```

## 6. 结果记录与对比模板

请把结果保存成 CSV/Markdown 表格发给 Mac 侧。每集一行，至少包含：

| 列 | 说明 |
|---|---|
| episode | 文件名/集号 |
| duration_s | ffprobe 视频时长 |
| audio_wall/user/sys_s | 抽音频 |
| asr_v1_wall/user/sys_s | THREADS=min(10,nproc) 的 V1 转写 |
| asr_v1_xRT | duration_s / asr_v1_wall（越大越快） |
| asr_v2_wall/user/sys_s | THREADS=4（可选） |
| build_wall_s | build_srt |
| burn_v1_wall_s / burn_v2_wall_s | 硬字幕烧录 |
| hard_v1_MB / hard_v2_MB | 输出大小 |
| 备注 | 失败/温度降频/其他 |

并附：CPU 型号/核心数/线程数、内存、OS 内核、Node/npm/ffmpeg 版本、是否插电、是否 VM/容器、`nproc`。对比时重点看：
- ASR：`xRT = 视频秒数 / 转写 wall 秒`（Mac V1 逐集 52.9–64.2x，总 56.9x；T=4 整批聚合约 84.6x）；x86 Linux 上若明显慢/快，注明 CPU 型号与核心数。
- 硬字幕：`xRT = 视频秒数 / 烧录 wall 秒`（Mac x264 单跑约 25–28x；注意两台机器 ffmpeg/libx264 版本不同会有差异，记录版本）；另外看 V1 `aac 160k` vs V2 `-c:a copy` 的耗时差和输出体积差。
- 公平性：同一批视频、同一模型版本、同一 Node/ffmpeg 大版本尽量对齐；每项跑两次取第二次（排除首次加载/建缓存），或至少注明是否冷启动；单独记录模型下载/首次加载时间，不和转写混在一起；校对是网络 LLM 耗时，不纳入本地性能对比。

## 7. 已知注意事项

- 仓库 `skill/scripts/transcribe.mjs` 当前默认 `THREADS=min(4,核数)`（V2 改动）；要对比 V1 必须显式传 `THREADS`（如 10）并记录实际值。
- 模型文件不进 git，由 `skill/scripts/setup.sh` 下载到 `skill/models/`（SenseVoice int8 约 239MB + tokens + Silero VAD，sha256 校验见 `setup.sh`）；模型下载耗时单独记录。
- 源视频是 1620×1080@30fps 静态课件，x264 veryfast crf21 很省码率；Linux 上若 `ffmpeg` 是旧版本或未带 libass/libx264，先换新版/静态构建再测。
- 需要在 Linux 上复现 V1 的“硬字幕音频重编码”而不是 V2 的 `copy`，否则烧录时间/体积不可直接对比 Mac V1（Mac V1 硬字幕音频约 151 kbps，V2 copy 后为源 AAC 86–122 kbps）。
- 如果 Linux 机器核心数 <10，`min(10,nproc)` 会小于 10；请记录 nproc，并可用 `THREADS=10` 额外测一次过订阅场景作参考。
- 如果要用 OpenAI/模型做校对或笔记：本指南不覆盖；只做本地流水线性能对比。
