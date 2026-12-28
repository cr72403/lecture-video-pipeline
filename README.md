# lecture-video-pipeline

本地讲课视频 → 中文字幕 + 讲解笔记的自动化流水线：**B 站下载 → SenseVoice 本地转写 → 分块 AI 校对 → SRT/ASS → 软字幕/硬字幕 MP4 → 抽帧核对 → 讲解笔记**。

本仓库记录了在 Apple M4 Mac 上实际跑完 **《高等数学（上）》8 集（4h25m44s，V1）** 与 **《大学物理》期末速成 9 集（5h03m08s，V2 整批实战）** 的两版流水线，全部结论有实测数据。

| 文档 | 内容 |
|---|---|
| [`docs/V1-current.md`](docs/V1-current.md) | **第一版**：实际安装的环境（无 brew 的便携 Node/ffmpeg）、skill 安装、bili-dl、逐步命令与参数、批处理编排、8 集实测表、已知问题 |
| [`docs/V2-improved.md`](docs/V2-improved.md) | **第二版**：线程调优、全局校对队列、音频 copy、下载加速、VideoToolbox 可选开关、CoreML/NPU 实测结论、验收清单 |
| [`docs/V2-verification-daxuewuli.md`](docs/V2-verification-daxuewuli.md) | **V2 整批实战验证**：大学物理 9 集 / 5h03m / 45 块校对的完整数据、时间线、监测指标与踩坑 |
| [`docs/V3-optimization.md`](docs/V3-optimization.md) | **V3 共同优化与公平基准方案**：Mac M4 + Linux Ultra 7 255HX 的 ASR 进程/线程配置、硬字幕 workers×x264 线程矩阵、跨平台同口径测量协议、V3 脚本规格与验收目标 |
| [`docs/V3-plan.md`](docs/V3-plan.md) | **V3 执行计划与方案修订**：评估原方案的 8 处口径问题、分阶段验收清单与执行边界（先规划、再优化、后实测） |
| [`bench-v3/linux/BENCH-V3-REPORT.md`](bench-v3/linux/BENCH-V3-REPORT.md) | **V3 Linux 实测报告（Ultra 7 255HX，2026-12-28）**：pilot → 完整 8 集结果、榜 A/榜 B、监控、抽帧、校验与 Mac 交接命令 |
| [`scripts/benchmark-v3.py`](scripts/benchmark-v3.py) | **V3 跨平台基准脚本**（纯标准库）：`env / asr-pilot / burn-pilot / asr-full / burn-full / report`，`Popen + os.wait4` 计时与资源采样 |
| [`docs/retrospective.md`](docs/retrospective.md) | **V1 项目复盘**：时间账、CPU/电源监测数据、GPU/NPU/VideoToolbox 对照实验数据、瓶颈排序 |
| [`docs/raw-v2-research.md`](docs/raw-v2-research.md) | V2 调研原始记录（ORT profile、bench 脚本、证据文件路径、官方文档引用） |

## 关键数字（V1 实测）

- 8 集总时长 **4h25m44s**；V1 端到端墙钟 **31 分 09 秒**（纯字幕 27 分 14 秒）。
- SenseVoice int8 + Silero VAD：合计 **280 s**，单集 27–41 s，**52.9–64.2x 实时**。
- 硬字幕烧录 libx264 veryfast crf21：合计 **626 s**，单集 63–89 s，**19.3–27.8x 实时**；软字幕 0–1 s/集。
- 41 个校对分块，3699/7337 行被 LLM 校对改动（**50.4%**）；`badPunct=0`；终 cue 7146 条。
- 交付：硬字幕 MP4 571 MB / 软字幕 MP4 491 MB / 8 篇讲解笔记（约 11.6 万字，130 张关键帧）。
- 瓶颈：本地计算仅约 15 分钟，其余约 16 分钟在等 LLM 校对/笔记返回。
- 监测（Apple M4 10 核、16 GB，批处理段 136 次采样）：load1 平均 10.45 / 最高 22.21；ffmpeg 平均 723% CPU / 最高 835%；ffmpeg 烧录期间限速全程 100%。

## 关键数字（V2 实战：大学物理 9 集）

- 9 集总时长 **5h03m08s**；45 个校对块，8218 行中 3376 行被改动（41.1%）；终 cue 7954 条，9 集全部 `badPunct=0`。
- 2 进程 × `THREADS=4` 并行转写：批次墙钟 **215 s，聚合约 84.6x**（V1 单路 `THREADS=10` 为 56.9x，吞吐 +49%）。
- 硬字幕 `libx264 veryfast crf21 + -c:a copy`：9 集全部通过；音轨保留源 AAC 87–123 kbps，总大小 531 MiB（软字幕 549 MiB）。
- 9 篇讲解笔记共 **141,785 字 / 169 张关键帧**；每集目录最终都只有 6 个交付物 + `工作文件/`。
- 墙钟：下载 124 s；字幕全完成从转写开始 **25m47s**（含下载 28m31s）；含笔记全部完成 **36m08s**。
- 字幕阶段吞吐 5.10 min/小时视频（V1 6.15，快约 17%）；含笔记 6.75 min/小时（V1 7.03）。
- 未达 V1 文档中「20–24 分钟」的预期：本批内容多 39 分钟、校对长尾 17 分钟、笔记拖到 21:32，且 p01/p02 双烧录互抢 CPU（详见验证文档第 5 节）。

## V1 vs V2 一眼看懂

| 维度 | V1（高数上 8 集） | V2（改进 + 大学物理 9 集实战验证） |
|---|---|---|
| ASR 线程 | `THREADS=min(10,核数)` → M4 用 10 | 仓库内默认改为 `THREADS=min(4,核数)`；批量 2 进程 ×4 线程（实测聚合 84.6x vs 56.9x） |
| 校对/烧录编排 | 先串行转写 8 集，再派 41 块校对；某集齐了才烧录 | 全局 8 并发队列；某集齐立刻校验+烧录，与其余集的 LLM 等待重叠；`burn_hardsub_v2.sh` 内建互斥锁，**同一时刻只烧 1 集** |
| 硬字幕音轨 | `-c:a aac -b:a 160k`（源 86k → 151k） | `-c:a copy`（保留源 87–123k，9 集验证通过） |
| 硬字幕视频 | `libx264 -preset veryfast -crf 21` | 保持 x264 默认；`BURN_ENCODER=vt` 仅为可选开关（实测更慢、更大） |
| 模型下载 | 单连接 curl、无续传，228MB 用 21 分钟 | **脚本已落地**：`setup.sh` 并行下载 + aria2c/curl 续传 + sha256 校验 + 与 npm 并行（镜像限速未重测）；另可打离线包 |
| GPU/NPU | 无（只用 CPU） | 实测后**不采用**：CoreML/NPU 方案在 SenseVoice int8 上慢于 CPU 4 线程且不释放 CPU（1.13.8 与 2.0.4 均验证） |
| 墙钟（含笔记） | **31 分 09 秒**（4h26m 内容） | **36 分 08 秒**（5h03m 内容；折合吞吐 6.75 vs 7.03 min/小时，含下载 7.15） |

## 快速开始（V1 可运行路径）

前置：macOS/Linux，Node ≥ 18、ffmpeg/ffprobe（含 libx264、libass）。本机无 brew 的安装方法见 `docs/V1-current.md`。

```sh
# 1) 安装 skill 依赖 + 模型（约 240 MB；慢时见 V2 下载优化）
SKILL_DIR=~/.config/opencode/skills/lecture-video-subtitles
mkdir -p "$SKILL_DIR" && cp -R skill/. "$SKILL_DIR/"
node "$SKILL_DIR/scripts/doctor.mjs" || sh "$SKILL_DIR/scripts/setup.sh"

# 2) 下载 B 站合集（需要 Edge 登录态，可改 BILI_DL_BROWSER）
cp scripts/bili-dl ~/.local/bin/ && chmod +x ~/.local/bin/bili-dl
bili-dl "https://www.bilibili.com/video/BV1J81hBPER4/"

# 3) 单集处理（详见 docs/V1-current.md 第 2 节；也可把 mp4 路径交给 agent 跑 skill）
#    核心命令：transcribe.mjs → build_srt.mjs → 切 200 行/块 → subagent 校对 → make_final.mjs
#    → 软字幕 mov_text + 硬字幕 libx264 → ffprobe/抽帧核验 → 讲解笔记
```

监测工具与 V2 参考脚本：

```sh
cp scripts/video-monitor ~/.local/bin/ && chmod +x ~/.local/bin/video-monitor
video-monitor start 我的批次
# V2 参考脚本：
scripts/v2/run_asr_parallel.sh <工作目录> [工作目录...]
BURN_ENCODER=x264 scripts/v2/burn_hardsub_v2.sh <工作目录> <NAME>   # 默认 -c:a copy
scripts/v2/finish_episode_v2.sh <NAME>   # 在 <工作目录> 下跑：make_final→软字幕→硬字幕→VERIFY
```

## 仓库结构

```
lecture-video-pipeline/
├── README.md
├── docs/
│   ├── V1-current.md              # 第一版完整用法/参数/实测
│   ├── V2-improved.md             # 第二版改动/实验数据/验收
│   ├── V2-verification-daxuewuli.md # V2 整批实战：大学物理 9 集
│   ├── retrospective.md           # V1 8 集批处理复盘
│   └── raw-v2-research.md         # CoreML/VideoToolbox 原始调研
├── skill/                   # lecture-video-subtitles（脚本、模板、参考；不含 models/node_modules）
├── scripts/
│   ├── bili-dl              # B 站合集下载（yt-dlp + Edge cookies）
│   ├── video-monitor        # 10 秒采样监测（load/限速/电源/内存/top 进程）
│   ├── validate_fixed.js    # 校对结果行数/ID 校验
│   ├── finish_episode.sh    # V1 单集 make_final + 软/硬字幕 + 校验 + 抽帧
│   └── v2/
│       ├── run_asr_parallel.sh  # 2 进程 × THREADS=4 并行转写
│       ├── burn_hardsub_v2.sh   # -c:a copy + 可选 BURN_ENCODER=vt
│       ├── finish_episode_v2.sh # V2 单集收尾：make_final→软→硬→verify
│       └── README.md
└── .gitignore
```

## 硬件与实测说明

- 机器：Apple M4 10 核（4 性能核 + 6 能效核）、16 GB、macOS arm64（无 Rosetta、无 brew）。
- 软件：Node v26.15.1；`sherpa-onnx-node@1.13.8`（V1）；ffmpeg/ffprobe 9.1 静态构建（martin-riedl.de）；`yt-dlp 2026.12.12`。
- 所有性能数字均为本机实测；300 s ASR 基准与 60 s 编码基准在压测进程退出后独占测量；VT 整集对照与 NPU 追加实验在批处理结束后测量。
- `mediaanalysisd` 会因新生成的 MP4 抢 100–200% CPU，做基准时注意避开。
- 详细原始数据：`~/Documents/视频字幕/处理阶段.log`、`~/Documents/视频字幕/监测记录/`。

## 来源说明

- `skill/` 来自随附的 `lecture-video-subtitles-skill.tar.gz`，本仓库仅整理去除 `models/` 与 `node_modules/` 后随仓库分发；若原作者另有许可要求，以其为准。
- 其余脚本（`bili-dl`、`video-monitor`、`finish_episode.sh`、`validate_fixed.js`、`scripts/v2/*`）与文档为本次运行整理。

## Linux 性能基准

在 Linux 上复现同批视频并采集 V1/V2 耗时，见 [LINUX-BENCHMARK.md](./LINUX-BENCHMARK.md)，一键脚本为 `scripts/benchmark-linux.sh <视频目录> <输出目录>`。

**V3（2026-12-28，Linux Ultra 7 255HX，同批 8 集 4h25m45s，`governor=performance`）**：跨平台脚本 `scripts/benchmark-v3.py`，完整结果见 [bench-v3/linux/BENCH-V3-REPORT.md](./bench-v3/linux/BENCH-V3-REPORT.md)。

- ASR 最优 `3 workers × T=4`（2 次中位）：**107.52 s，148.31x，18.18 有效核**；榜 B 固定 `1 worker × T=4`：219.19 s，72.74x，6.88 有效核（快 2.04×，3 轮文本签名一致）。
- 烧录最优 `1 worker × threads=10 × tune=stillimage × audio=copy`（3 次中位）：**739.68 s，21.56x，7.24 有效核，输出 440.03 MiB**；榜 B `1w × auto × off × aac160`：739.38 s，21.56x，573.90 MiB（体积 −23.3%，速度持平；未达原方案 <700 s 目标）。
- 本地合计（ASR+烧录）：**847.20 s（14 分 07 秒）**，同口径榜 B 958.57 s（−11.6%）；旧 Linux V1 973.5 s（−13.0%）、V2 1042.0 s（−18.7%）为历史参照。旧 Mac 910 s 因输入/软件版本不同，不能直接比较；Mac V3 待运行同脚本后合并。
- 所有 32 个完整烧录输出通过 H.264+AAC/时长校验（误差 0.0 s）；p01 抽 5 帧核对字幕正常；测试后已恢复 `powersave`。
