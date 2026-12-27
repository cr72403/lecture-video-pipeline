# V2（第二版）：改进方案、实测依据与落地脚本

> V2 = 在 V1 跑完 8 集基础上的改进版。原则：**先测再改，默认路径保持质量与兼容性，所有“GPU/NPU 加速”必须用数据说话**。  
> 数据环境：Apple M4 10 核（4P+6E）/ 16 GB / macOS arm64；`sherpa-onnx-node` 1.13.8（V1）与 2.0.4（NPU 追加实验）；ffmpeg 9.1（martin-riedl 静态构建）。  
> 未特别说明的 300 s 音频基准为 p01 前 300 s，47 段，Silero VAD 同 V1，干净独占测量（压测进程退出后）。

## 0. 一页结论

| 改动 | 类型 | 实测/预期 | 状态 |
|---|---|---|---|
| `THREADS` 默认 10 → 4–6；批量 2 进程并行 | P0 | p08 整集：t4 18.25 s（78.2x）vs t10 22.90 s（62.3x）；**9 集 5h03m 批量墙钟 215 s（聚合约 84.6x，V1 56.9x）** | 已整批验证 |
| 全局 8 并发校对队列；某集齐即刻 make/软/硬字幕，与 LLM 等待重叠 | P0 | 45 块整批完成；字幕全部完成从转写开始 25m47s（V1 27m14s，内容多 39 分钟）；含笔记 36m08s。**未达 20–24 分钟**，且同一时刻只应烧 1 集 | 已整批实战，见 `V2-verification-daxuewuli.md` |
| 硬字幕 `-c:a copy` 替代 `aac -b:a 160k` | P0 | 音频保留源 AAC 87–123 kbps；9 集硬字幕合计 531 MiB（软字幕 549 MiB）；全部时长一致 | 9 集全片验证 |
| 模型下载多连接/续传/sha256 + 与 npm 并行 + 离线包 | P1 | 首次 21 分钟 → 目标 1.5–3 分钟（若按连接限速） | **脚本已落地**（`skill/scripts/setup.sh`：aria2c/curl 续传 + sha256 + 并行）；镜像限速未重测 |
| 显式 `ASS_FONT` 消除 `PingFangUI.ttc` 告警 | P1 | 避免跨 macOS 版本字形 fallback 漂移 | 告警已确认，字体待复验 |
| `BURN_ENCODER=vt` 可选开关（默认仍 x264） | P2 | VT 慢 2–3 倍、体积 3–6 倍，但低 CPU | 已实测，不设默认 |
| CoreML / NPU ASR | **不做** | 1.13.8 与 2.0.4 均实测慢于 CPU 4 线程，ANE 配置无收益且 CPU 占用不降 | 已验证 |
| 校对块 200→300 行、笔记抽帧减量 | P2 | 可能减少波次/视觉耗时 | 未测，保持默认 200 行 |

---

## 1. P0：ASR 线程调优 + 两进程并行

### 1.1 证据

**300 s 音频（1.13.8）**

| 线程数 | 加载 ms | 解码 ms | 加载后总 ms | xRT |
|---|---|---|---|---|
| 10（V1 默认） | 379 | 4808 | 5903 | 50.8x |
| 8 | 370 | 3622 | 4678 | 64.1x |
| 6 | 362 | 3588 | 4544 | 66.0x |
| **4** | **339** | **3110** | **3947** | **76.0x** |

原因：M4 是 4 性能核 + 6 能效核。ONNX Runtime 同步执行时，10 线程把 6 个 E 核拉进来等屏障；4 线程只占约 4.25 核（整集实测 user 77.5 s / real 18.25 s）却最快。

**整集 A/B（p08，23:47，串行独占）**

```
THREADS=4  墙钟 18.25 s  → 78.2x   segments.json 与 t10 bit-identical（cmp 通过）
THREADS=10 墙钟 22.90 s  → 62.3x   同上
```

**两进程并行（各 `THREADS=4`）**

| 任务 | 时长 | 完成墙钟 | 备注 |
|---|---|---|---|
| p08 中值定理 | 23:47 | 30 s | 单跑 18.25 s；并行时被拖慢，但 `segments.json` 仍与串行 t4 一致 |
| p07 微分方程 | 35:56 | 41 s | — |
| 合计 | 59:43 | **41 s**（聚合约 87x） | 对比 V1 串行 t10（27+37=64 s）快约 36%；对比串行 t4（估算 46 s）只快约 10% |

每个进程 RSS 约 1.03–1.10 GB（实测 1057–1131 MB）；16 GB 机器建议最多 2 个并行。`THREADS` 环境变量仍可覆盖。V2 已把仓库内 `skill/scripts/transcribe.mjs` 的默认值改为 4：

```js
// V1：const THREADS = Number(process.env.THREADS || Math.min(10, availableParallelism()))
// V2（仓库当前默认）：
const THREADS = Number(process.env.THREADS || Math.min(4, availableParallelism()))
```

**批量转写参考脚本 `scripts/v2/run_asr_parallel.sh`**：最多 2 个目录并行，每进程 `THREADS=4`，完成后打印 `done:`。用法：

```sh
scripts/v2/run_asr_parallel.sh ~/Documents/视频字幕/高数上_p01_…_字幕 ~/Documents/视频字幕/高数上_p02_…_字幕
# 或传多个目录，脚本按 2 并发跑；目录内需已有 audio16k.wav
```

注意：批量转写阶段**不要同时烧录**（两者都吃满 CPU）；烧录留到等 LLM 校对时做。

---

## 2. P0：全局校对队列 + 烧录与 LLM 等待重叠

### 2.1 问题

- V1：Phase A 先串行转写完 8 集（5 分 05 秒），然后 8 集的 41 个 chunk 分散派发；单集 4–6 块，但每集 fixed 齐了才 `make_final` + 烧录（每集 63–89 s）。转写/烧录等本地 CPU 与 LLM 等待之间的空隙没有完全利用。
- 8 集共 41 块（p01=6、p02=5、p03=5、p04=5、p05=6、p06=5、p07=5、p08=4），subagent 并发上限 8 → 至少 6 波。

### 2.2 V2 编排（伪流程）

```
阶段 0：抽音频（8 集并行 ffmpeg，几十秒）
阶段 1：2 进程 × THREADS=4 转写 → 各自 build_srt → 切 chunks（约 2–3 分钟）
阶段 2：
  globalQueue = 所有集的全部 chunks（41 个）
  while globalQueue 非空 或 有集未完成字幕:
    若 活跃 subagent < 8 且 queue 非空: 派下一个 chunk（提示词带本集术语表）
    chunk 回来: validate；该集 fixed 齐全 → 立即 make_final + 软字幕 + 硬字幕（后台，1 个烧录并行即可，避免与后续 ASR 抢核；ASR 已结束）
    某集字幕完成 → 可立即派讲解笔记 subagent（与剩余校对并行，但注意总 subagent 并发上限 8）
  规则：ASR 阶段不烧录；烧录只和“等 LLM”重叠。
```

- 预期：墙钟从 31 分钟降到约 20–24 分钟（校对 6 波 LLM 等得越久收益越大；若单块校对很快，收益收敛到本地计算约 12–13 分钟 + 尾部）。**整批实测未达到该目标：大学物理 9 集（5h03m）处理后段 34m04s、按内容折算单位时长吞吐比 V1 快约 4%，详见第 10 节与 `docs/V2-verification-daxuewuli.md`。**
- 需保留：`validate_fixed.js` 逐集检查；`finish_episode.sh` 写 `处理阶段.log` 并加时间戳；烧录同时在跑时记录 load/CPU 供复盘。
- 可选：`video-monitor` 在每个阶段 `mark` 一行，便于事后按阶段切片统计。

### 2.3 校对质量注意

- 并发上限是 harness 层（本次 8），不要超；超过会报 `subagent limit reached`。
- 每块提示词必须带本集专属术语表；只让 subagent 回一行 `chunkN done <改动行数>`，避免主上下文膨胀。
- 不建议在未验证前把 200 行/块改 300：块数 41→28（6→4 波）看似省等待，但单块输出更长，截断/漏改风险上升；要做需对比漏改率与重试率。

---

## 3. P0：硬字幕音轨 `-c:a copy`

V1 命令（重编码音频）：

```sh
ffmpeg -hide_banner -loglevel error -y -i input.mp4 -vf "ass=$NAME.ass" \
  -c:v libx264 -preset veryfast -crf 21 -c:a aac -b:a 160k -movflags +faststart "${NAME}_硬字幕.mp4"
```

V2 命令（推荐）：

```sh
ffmpeg -hide_banner -loglevel error -y -i input.mp4 -vf "ass=$NAME.ass" \
  -c:v libx264 -preset veryfast -crf 21 -c:a copy -movflags +faststart "${NAME}_硬字幕.mp4"
```

实测依据：

- 源视频音轨已是 AAC 86 kbps（B 站下载源，mp4 容器）；V1 重编码输出约 151 kbps。
- 10 s 片段验证：`-c:a copy` 输出音频 codec `aac`、bit_rate 92303，与源一致；容器/时长正常。
- 预计每集省约 15–25 MB（按时长 × 码率差估算），同时省一点音频编码 CPU。

本仓库 `scripts/v2/burn_hardsub_v2.sh` 已把上述命令 + 可选 `BURN_ENCODER=vt` + 校验封装好；默认走 x264 + `-c:a copy`。

---

## 4. P1：模型下载与首次安装提速

V1 `skill/scripts/setup.sh` 问题：

- `curl ... -o "$tmp"` 无 `-C -`；失败/超时从 0 重下。
- `npm install` 与模型下载串行。
- 实测 `model.int8.onnx` 239,233,841 B / 约 1260 s ≈ 190 KB/s（1.5 Mbps），21 分钟。

V2 已落地到 `skill/scripts/setup.sh`：

1. 多连接分片 + 续传：有 `aria2c` 时用 `aria2c -x16 -s16 -k1M --continue=true --file-allocation=none`；没有时用 `curl -C -` 断点续传，失败自动删临时文件重下；支持 `HF_ENDPOINT` / `HF_ENDPOINT_MIRROR` 双源。
2. `tokens.txt`、`silero_vad.onnx` 与主模型**并发下载**；`npm install` 与三个下载同时进行（npm 包仅 ~36 MB，实测 6 秒）。
3. 固定大小 + sha256 校验（model.int8.onnx `c71f0ce0…2cd51`、tokens.txt `f449eb28…9a1dc`、silero_vad.onnx `a35ebf52…1f5af28`），校验失败自动换源重试；已有正确文件直接跳过。
4. 仍需注意：hf-mirror 若按 IP 总限速，多连接不会线性加速；届时可发布离线包（把 `models/` 打进 GitHub Release 资产或 skill 压缩包），新机器 0 下载时间。
5. 缓存查找（跨批次复用 `~/.cache` 同 hash 模型）暂未实现。

预期：若 hf-mirror 限制是按连接限速，16 连接理论约 1.3–2.6 分钟；若按 IP 总限速则需离线包。**需实测确认**。

---

## 5. P1：字体与环境细节

- 显式 `ASS_FONT`：V1 默认 `PingFang SC`，ffmpeg 日志出现 `Error opening font: .../PingFangUI.ttc`；虽然抽帧正常（fallback），建议在 macOS 上选用确实可加载的字体（例如通过 `fc-list` / 系统字体册确认），改完必须抽 2–3 帧核对字幕字形与位置。
- 宿主安装脚本化（macOS arm64 无 brew）：
  - Node v26.15.1 解压 `~/.local/node`，软链 `~/.local/bin/{node,npm,npx}`；
  - ffmpeg/ffprobe 9.1 用 martin-riedl.de 的 arm64 静态包；
  - `~/.zshenv` 加 PATH；`yt-dlp` universal binary；Edge cookies 方式由 `bili-dl` 封装。
  - 可在仓库加 `scripts/bootstrap-macos-arm64.sh`（本版未纳入自动脚本，按 `docs/V1-current.md` 手工步骤即可复现）。

---

## 6. P2：VideoToolbox 硬件编码（可选，不默认）

### 6.1 60 s 样本实测（p01 600–660 s，1620×1080@30fps）

| 方案 | 墙钟 | 速度 | ffmpeg CPU | 输出大小 |
|---|---|---|---|---|
| **libx264 veryfast crf21（V1/V2 默认）** | **2.17 s** | **27.6x** | ~803% | **2.07 MB** |
| h264_videotoolbox `-b:v 5M -allow_sw 1` | 6.94 s | 8.6x | ~140% | 12.19 MB |
| h264_videotoolbox `-b:v 2M -allow_sw 1` | 6.91 s | 8.7x | ~134% | 10.88 MB |
| h264_videotoolbox `-q:v 60 -allow_sw 1` | 6.59 s | 9.1x | ~132% | 6.91 MB |
| hevc_videotoolbox `-q:v 60 -allow_sw 1 -tag:v hvc1` | 7.16 s | 8.4x | ~137% | 6.81 MB |

**整集 p08 追加**：`h264_videotoolbox -profile:v high -b:v 1500k -maxrate 3000k -bufsize 6000k -allow_sw 0`：161.37 s，输出 244 MB；V1 x264：74 s，51 MB。

### 6.2 结论与开关

- 本批是静态课件画面，x264 极省码率；VT 每帧都走硬件编码会话，**更慢且体积大 3–6 倍**。不替换默认。
- 仅当“必须与转写并行烧录且宁可大文件”时使用 `BURN_ENCODER=vt`；`scripts/v2/burn_hardsub_v2.sh` 已实现：
  - `h264_videotoolbox -b:v 2M -maxrate 3M -bufsize 6M -allow_sw 1`（可调 `VT_BITRATE`）
  - 或 `hevc_videotoolbox -q:v 60 -allow_sw 1 -tag:v hvc1`（HEVC 兼容性差，慎用）
- 质量验收：同集对比 x264/VT 文件大小 + 抽帧字幕肉眼对比（可用 VMAF，见 `docs/raw-v2-research.md` 命令，但本次未产出汇总数字，不引用 VMAF 数值）。
- 注意：`-vf ass=...` 滤镜仍由 CPU 渲染，`-c:v copy` 不可用；VT 只省编码 CPU。

---

## 7. 不做：CoreML / NPU for ASR（含最新 2.0.4 追加实验）

用户提到“可以用 NPU，虽然可能比 CPU 慢，但 CPU 满载时可以调 NPU”。我们顺着查了 GitHub 与 npm，并做了实测：

### 7.1 1.13.8（V1 包）

- `libsherpa-onnx-c-api.dylib` 引用 `_OrtSessionOptionsAppendExecutionProvider_CoreML`，`libonnxruntime.dylib` 导出它；`provider:'coreml'` 真能注册（ORT profile 287 个 CoreML EP 事件）。
- 但 v1.13.8 `session.cc` 的 `kCoreML` 分支写死 `coreml_flags=0`，**不转发** `MLComputeUnits` / `ModelFormat` / `ModelCacheDirectory`；`provider:'coreml'` 只能用默认 ALL。
- 300 s 音频 4 线程：CPU 3110 ms 解码 / 76.0x；CoreML 3978 ms / 61.6x；加载 0.34 s → 2.1 s；文本非 bit-exact。

### 7.2 2.0.4 + PR #4353 配置（按 GitHub 线索）

- 来源：GitHub PR #4353 `Pass CoreML provider options through the provider config file`，2026-12-07 合并（commit `a9aaed6`）；官方 FAQ 说 v2.0.3 及更早不含，需该提交后的构建；npm 最新已是 `sherpa-onnx-node@2.0.4`。
- 在临时目录 `npm install sherpa-onnx-node@2.0.4`（不改 V1 skill 依赖），配置文件：

```
# coreml_ne.config
MLComputeUnits=CPUAndNeuralEngine
ModelCacheDirectory=/path/to/coreml-cache
LogSeverityLevel=1
```

- 300 s 音频、4 线程实测（2.0.4）：

| 配置 | 加载 ms | 解码 ms | 加载后总 ms | xRT | 进程 user CPU |
|---|---|---|---|---|---|
| cpu 4 线程 | 349–380 | 2916–3011 | 3654–3775 | **79.5–82.1x** | 16.81 s |
| coreml 默认（ALL） | 2089 | 3676 | 4455 | 67.3x | — |
| coreml `CPUAndNeuralEngine`（缓存后） | 1546–1569 | 3611–3685 | 4393–4483 | 67.6–68.3x | 20.26 s |
| coreml `CPUOnly` 对照 | 1749 | 3615 | 4404 | 68.1x | 20.40 s |
| coreml `CPUAndGPU` | 1932 | 4095 | 4894 | 61.3x | 21.88 s |
| coreml `ALL` | 2092 | 3729 | 4527 | 66.3x | 20.67 s |
| coreml `CPUAndNeuralEngine` + `ModelFormat=MLProgram` | — | — | — | 创建失败：`Failed to build the model execution plan ... error code: -7` | — |

- ORT 日志：`number of partitions supported by CoreML: 354, number of nodes in the graph: 5953, number of nodes supported by CoreML: 827`。
- **判读**：
  1. 2.0.4 确实接受了配置文件（不再写死 flags），但 `CPUAndNeuralEngine` 不比 `CPUOnly` 快（3.611 s vs 3.615 s），说明 ANE 对当前 SenseVoice int8 图没有产生有效加速；可能 CoreML 实际把可支持分区放在 CPU 或收益被分区切换抵消。
  2. CoreML 路径总 CPU 时间（user 20.26–20.40 s）高于纯 CPU 4 线程（16.81 s）：它不仅不更快，也**没有释放 CPU**；所以“CPU 满载时调到 NPU”在当前的收益不成立。
  3. `ModelFormat=MLProgram` 对 SenseVoice 动态 shape 直接编译失败；`RequireStaticInputShapes=1` 未继续尝试（预期会限制动态音频长度/VAD 段）。
  4. 结论：**V2 默认 CPU 4–6 线程**；不为 CoreML 改依赖/自行编译。若未来要试：等 sherpa-onnx 对 SenseVoice int8 的 CoreML 算子覆盖提升，或换引擎（whisper.cpp Metal、MLX Whisper 等），后者需重新做中文数学术语与公式的校对质量评估。

复现脚本/日志在 `docs/raw-v2-research.md` 与临时目录 `.../opencode/v2research/`（`bench204.mjs`、`coreml_*.config`、`run_*.out/err`）。

---

## 8. 其他改进（P2 / 未验证）

- **校对**：41 块（200 行/块）是墙钟主因。块大小/并发上限/模型选择需做 A/B；不建议盲目加块大小。
- **讲解笔记**：8 篇笔记各抽 10–26 张关键帧；可压到 8–12 张并把“抽帧 + 视觉核对”集中批量做，减少视觉 token 与启动开销；笔记里的例题答案必须继续人工/独立验算。
- **监测**：`video-monitor report` 已重写 awk 解析（跳过 `#`/`>>>` 行，修正限速与进程统计，新增 load5/load15、最低限速、ffmpeg/node/mediaanalysisd 的平均/最高 CPU），已用 V2 207 次采样日志验证；阶段 `mark` 与报告自动按阶段切片尚未实现。基准测试时先排除 `mediaanalysisd`/后台任务，记录电源状态。
- **产物清理**：`finish_episode.sh` 可增加 `--clean` 在笔记完成后自动把中间产物移入 `工作文件/`；`validate_fixed.js` 可在 finish 前强制执行。

---

## 9. V2 落地脚本与验收清单

本仓库提供：

- `scripts/v2/run_asr_parallel.sh`：最多 2 路并行转写（每路 `THREADS=4`），输出日志。
- `scripts/v2/burn_hardsub_v2.sh`：硬字幕封装，默认 `libx264 veryfast crf21 + -c:a copy`；`BURN_ENCODER=vt` 可切 VideoToolbox；带 ffprobe 时长/音轨校验；内建烧录互斥锁（同时只允许 1 个硬字幕任务，可用 `BURN_LOCK_DIR` 改锁目录）。
- `scripts/v2/finish_episode_v2.sh`：单集收尾 make_final → 软字幕 → 烧录（自动走锁）→ VERIFY_V2 + 抽帧。
- `skill/scripts/transcribe.mjs`：默认 `THREADS=min(4,核数)`。
- `skill/scripts/setup.sh`：并行下载 + 续传 + sha256 校验（已通过 `sh -n`，镜像限速未重测）。
- `scripts/v2/README.md`：用法与验证状态。

合入 V2 后至少跑一遍以下验收：

1. **转写**：抽一集用 `THREADS=4` vs `THREADS=10` 各跑一次，`cmp segments.json` 一致、墙钟更快；再造 2 集并行记录总墙钟。
2. **硬字幕**：抽 10 s 片段验证 `-c:a copy` 输出 `codec_name=aac` 且时长一致；整集烧录后抽帧确认字幕位置；对比大小（预期比 V1 小约 15–25 MB/集）。
3. **编排**：整批跑一次，记录墙钟与 `处理阶段.log`；目标较 V1 31 分钟缩短 ≥8 分钟，同时 8 篇笔记与字幕全部通过原有质量检查。
4. **安装**：全新环境（或清理模型后）跑新版下载脚本，记录耗时与 sha256 校验结果。
5. **不引入回归**：`badPunct=0`、硬/软字幕时长与源一致、软字幕 `mov_text` + `chi`、目录根仍只 6 个交付物。

## 10. 整批实战验证（《大学物理》期末速成 9 集）

2026-12-27 用本仓库 V2 脚本完整跑了新批次 **9 集 / 5h03m08s / 45 个校对块**，完整表见 [`V2-verification-daxuewuli.md`](V2-verification-daxuewuli.md)。要点：

- **已验证成立**：2 进程 × `THREADS=4` 批量转写墙钟 **215 s（84.6x，V1 56.9x）**；`-c:a copy` 9 集全片通过（音轨 87–123 kbps，硬字幕 531 MiB < 软字幕 549 MiB）；全局校对 + 完成即烧录让字幕阶段吞吐从 6.15 提到 **5.10 min/小时视频（快约 17%）**。
- **未达预期**：含笔记总墙钟 **36m08s**（含下载；V1 为 31m09s 但内容少 39 分钟、少 4 块），折合吞吐仅从 7.03 提到 6.75 min/小时；"20–24 分钟"不成立。校对各集长尾到第 17 分钟、9 篇笔记最后到 21:32，是主要墙钟来源。
- **新踩坑**：
  1. **不要同时烧 2 集**：p01 与 p02 同时烧录，两个 x264 各吃约 800% CPU，速度从 26–28x 掉到 17x/16.6x（215 s + 240 s）。已给 `burn_hardsub_v2.sh` 加互斥锁，同一时刻只烧 1 集。
  2. **subagent 可能先回 done 但文件没写**：本批 3 次（p05 c4、p08 c3、p07 c2），靠 `validate_fixed.js` 拦下/追问重写；绝不只凭回复判完成。
  3. **笔记抽帧要限量**：p09 抽了 37 帧、p01 笔记 26,454 字；提示词把抽帧限制在 10–16 张并控制篇幅。最终 9 篇笔记 141,785 字 / 169 帧。
  4. **监测报告脚本解析 bug**：`video-monitor report` 的“限速采样 / 活跃进程”计数不准；**已重写 awk 解析并验证**（207 次采样：load1 avg 8.54 / max 29.31，限速 100% 全程，ffmpeg 出现 68 次、平均 657.8% / 最高 835.5%，node 23 次、平均 378.0% / 最高 465.5%）。
- 新增可执行脚本：`scripts/v2/finish_episode_v2.sh`（make_final → 软字幕 → `burn_hardsub_v2.sh` → `VERIFY_V2` 追加日志 + 抽帧）。
