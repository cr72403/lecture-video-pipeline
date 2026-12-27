# V2 加速调研：Apple M4 上的 Sherpa-ONNX CoreML 与 ffmpeg VideoToolbox（只读调研）

日期：2026-12-27（约 20:33–20:40）  
机器：Apple M4，10 核（4P+6E），16 GB，macOS arm64（无 Rosetta），Node v26.15.1，调研时已接 AC 电源  
Skill：`~/.config/opencode/skills/lecture-video-subtitles`（sherpa-onnx-node@1.13.8 + SenseVoice int8 + Silero VAD）  
临时目录：`/private/var/folders/5j/fc3kl14d18n3mzlsdm1spdzr0000gn/T/opencode/v2research/`（下文简称 `$TMP`）

---

## 0. 结论速览

| 方向 | 结论 | 关键证据 |
|---|---|---|
| ASR 用 CoreML / GPU | **可以用，但实测没有收益，不建议默认开启** | npm 包 1.13.8 的 dylib 已链接 CoreML，`provider:'coreml'` 真能走 `CoreMLExecutionProvider`（profile 中 287 个 CoreML kernel 事件）；但 300s 音频 `coreml` t=4 解码 3.98s，慢于 `cpu` t=4 的 3.11s；模型加载还从 0.35s 涨到 2.1s；输出文本有细微差异（`？`/`。`、`这章`/`这张`） |
| 硬字幕用 VideoToolbox | **编码器可用且与 `ass` 滤镜兼容，但在本批“静态板书”内容上比 libx264 veryfast crf21 更慢、文件是 x264 的 3.3–5.9 倍** | 60s 1080p30 样本：x264 2.17s/2.07MB（27.6x）；h264_videotoolbox 5M 6.94s/12.2MB；q:v 60 6.59s/6.9MB；hevc_videotoolbox q60 7.16s/6.8MB。VT 只是把 ffmpeg CPU 从 ~800% 降到 ~140%（还有 XPC 进程未计入） |
| 真正值得做的 V2 | ① ASR `THREADS` 默认 10 → 4–6（并可 2 进程并行跑多集）；② 校对（LLM）期间并行烧录/转写，跨集调度校对 chunk；③ 模型下载改多连接分片+断点续传；④ 硬字幕 `-c:a copy`；⑤ 保留 libx264 默认，VT 只作可选项 |
| 不建议 | 为了 CoreML 自行编译 sherpa-onnx（当前包已带 CoreML，瓶颈是 SenseVoice int8 算子覆盖/fallback）；整批切换 VideoToolbox |

---

## 1. 已安装包与当前环境（证据）

### 1.1 sherpa-onnx-node 1.13.8

```
$ ls ~/.config/opencode/skills/lecture-video-subtitles/node_modules/sherpa-onnx-node
README.md addon-static-import.js addon.js audio-tagg.js ... non-streaming-asr.js ... types.js vad.js
$ cat .../package.json  → dependencies: { "sherpa-onnx-node": "1.13.8" }

$ ls ~/.config/opencode/skills/lecture-video-subtitles/node_modules/sherpa-onnx-darwin-arm64
libonnxruntime.dylib (29,006,384 B)
libsherpa-onnx-c-api.dylib (4,275,368 B)
libsherpa-onnx-cxx-api.dylib (161,936 B)
sherpa-onnx.node (644,448 B)
```

- `types.js` 中 `OfflineModelConfig` 明确声明 `@property {number} [numThreads]` 和 `@property {string} [provider]`（第 313–318 行；另 `OfflineRecognizerConfig.modelConfig` 第 401–403 行）。
- `non-streaming-asr.js` 把 config 原样传给原生 addon：`this.handle = addon.createOfflineRecognizer(this.config)`。
- 上游 v1.13.8 Node addon 源码 `scripts/node-addon-api/src/non-streaming-asr.cc`（实际 include 自 `harmony-os/.../non-streaming-asr.cc`）在 `GetOfflineModelConfig` 中：`SHERPA_ONNX_ASSIGN_ATTR_STR(provider, provider);`，即 **provider 字符串从 JS 透传到 C API**，不是摆设。
- 二进制内版本串：`strings libsherpa-onnx-c-api.dylib | grep -E '^v?1\.13\.8$'` → `1.13.8`；ORT 版本串 `1.28.2`。

### 1.2 CoreML 链接与编译证据

```
$ nm -u libsherpa-onnx-c-api.dylib | grep -i coreml
_OrtSessionOptionsAppendExecutionProvider_CoreML          # 未定义符号：运行时向 libonnxruntime 取
$ nm -gU libonnxruntime.dylib | grep -i coreml
_OrtSessionOptionsAppendExecutionProvider_CoreML          # 已导出
$ otool -L libonnxruntime.dylib | head -4
  .../libonnxruntime.dylib
  /System/Library/Frameworks/CoreML.framework/Versions/A/CoreML
$ strings libonnxruntime.dylib | grep ExecutionProvider | sort -u
AzureExecutionProvider / CPUExecutionProvider / CoreMLExecutionProvider / DmlExecutionProvider / WebGpuExecutionProvider / XnnpackExecutionProvider
$ lipo -info libsherpa-onnx-c-api.dylib libonnxruntime.dylib
Non-fat file: ... architecture: arm64
```

注意：`strings libsherpa-onnx-c-api.dylib | grep -i coreml` 计数为 0（"coreml" 字面量没有作为独立字符串出现），所以**不能只靠 strings 判断**；以 `nm` 符号 + 运行时行为 + ORT profile 为准。  
上游 `sherpa-onnx/csrc/session.cc`（tag v1.13.8）中对应分支：

```cpp
#if defined(__APPLE__) && (ORT_API_VERSION >= 15) && !defined(SHERPA_ONNX_DISABLE_COREML)
  uint32_t coreml_flags = 0;
  (void)OrtSessionOptionsAppendExecutionProvider_CoreML(sess_opts, coreml_flags);
#else
  SHERPA_ONNX_LOGE("CoreML is for Apple only since onnxruntime>=1.15. Fallback to cpu!");
#endif
```

### 1.3 provider 运行时报文（`provider.cc` 实证）

用 `$TMP/probe_coreml.mjs` 分别以 `provider: 'coreml' | 'cuda' | 'cpu'` 创建 recognizer 并解码 1s 噪声：

- `coreml`：启动约 2353 ms，**无任何 fallback 警告**，正常返回结果；
- `cuda`：打印 `session.cc:GetSessionOptionsImpl:355 Please compile with -DSHERPA_ONNX_ENABLE_GPU=ON. Available providers: CoreMLExecutionProvider, CPUExecutionProvider, . Fallback to cpu!`，然后回退 CPU（427 ms）；
- 传错 provider 字符串（如 `"cpu 10"`）打印 `provider.cc:StringToProvider:37 Unsupported string: ... Fallback to cpu`。

→ `coreml` 是被识别的 provider，且在 1.13.8 的 macOS npm 包中**确实注册成功**。

### 1.4 证明 CoreML 真在跑的 ORT profile

用 `provider="coreml:$TMP/prof_coreml.config"`（配置文件内容 `ProfilingFilePrefix=$TMP/prof_coreml`、`LogSeverityLevel=0`；v1.13.8 在 switch 之前会解析这些通用 session 选项）跑 6s 音频，生成 `prof_coreml_2026-12-27_20-35-49_090.json`：

```
coreml profile: events 4803; 按 provider 统计事件: {"CoreMLExecutionProvider":287,"CPUExecutionProvider":4512}
  kernel 累计时长(us): CoreML 38070, CPU 102451; CoreML 分区节点 287 个（如 `..._CoreML_..._0` …，相邻 CPU 节点含 DynamicQuantizeLinear / MatMulInteger / Sin / Cos / Range / Shape / Cast 等）
cpu    profile (prof_cpu_2026-12-27_20-36-01_433.json): {"CPUExecutionProvider":3412}, 累计 150769 us
```

→ **CoreML EP 确实被使用**，但它是“按算子/子图切分”的：量化算子（MatMulInteger、DynamicQuantizeLinear）、Sin/Cos 等仍在 CPU；整图被切成两百多个 CoreML 小分区，每次 decode 要来回切换。这解释了为什么总耗时没有变快。

### 1.5 官方文档要点（已核对）

来源：`https://k2-fsa.github.io/sherpa/onnx/faqs/coreml-provider-config.html`（"How do I configure the Core ML execution provider on macOS and iOS?"）

- 用法：`provider="coreml"` 或 `provider="coreml:/path/to/coreml.config"`；"Every API that accepts a provider string accepts it."
- Requirement：仅 macOS/iOS；**macOS 上用静态 ONNX Runtime（`-DBUILD_SHARED_LIBS=OFF`）会禁用 CoreML**，需 shared；npm 包是分离的 `libonnxruntime.dylib`，满足。
- CoreML 选项（`MLComputeUnits=ALL|CPUOnly|CPUAndGPU|CPUAndNeuralEngine`、`ModelFormat=NeuralNetwork|MLProgram`、`RequireStaticInputShapes`、`ModelCacheDirectory` 等）**需要含 PR #4353 的构建，文档明说 `v2.0.3` 及更早没有**。我在 v1.13.8 的 `session.cc` 里确认 `Provider::kCoreML` 分支写死 `coreml_flags = 0`，**不转发配置里的 CoreML 选项**；配置文件只能影响通用 session 选项（`LogSeverityLevel`、`ProfilingFilePrefix`、`SessionConfig.*` 等，已用 profile 实测）。
- 文档原话："Whether Core ML is faster than `provider="cpu"` depends on the model and the device, so measure both."
- 无 `ModelCacheDirectory` 时 CoreML 每次创建 session 都要转换+编译（对应我测到的 ~2.1s 加载 vs CPU 0.35s）；且文档提醒缓存按模型路径/key 复用、不检测模型更新。

### 1.6 实测：CoreML vs CPU（SenseVoice int8 + Silero VAD）

脚本 `$TMP/bench_asr.mjs`：读 `~/Documents/视频字幕/高数上_p01_极限与连续_字幕/工作文件/audio16k.wav`（16k 单声道），取前 N 秒，复刻 `transcribe.mjs` 的 VAD 参数（threshold 0.5 / minSilence 0.35 / minSpeech 0.25 / maxSpeech 18 / window 512）逐段 decode。所有数据为 **ffmpeg 压测进程退出后** 的干净测量（第一次测量时被其他 ffmpeg 占用 790% CPU 污染，已作废；脚本/日志保留在 `$TMP`）。

**90s 音频**（15 段，527 字）：

| provider | threads | loadMs | decodeMs | VAD/开销 ms | 加载后总 ms | xRT（加载后） | 进程 RSS |
|---|---|---|---|---|---|---|---|
| cpu | 10 | 352–373 | 1383–1414 | 300 | 1686–1714 | 52.5–53.4x | 1032 MB |
| cpu | 8 | 372 | 1239 | 331 | 1569 | 57.3x | 1030 MB |
| cpu | 6 | 358 | 1222 | 298 | 1520 | 59.2x | 1031 MB |
| coreml | 4 | 2063–2184 | 1265–1543 | 277–288 | 1542–1831 | 49.1–58.4x | 1098 MB |
| coreml | 8 | 2115 | 1394 | 310 | 1704 | 52.8x | 1094 MB |
| coreml | 2 | 2135 | 1547 | 221 | 1768 | 50.9x | 1085 MB |
| coreml | 10 | 2087 | 1485 | 292 | 1777 | 50.6x | 1096 MB |

**300s 音频**（47 段，同一起始 300s，同分段）：

| provider | threads | loadMs | decodeMs | VAD 开销 ms | 总 ms（不含加载） | 总 xRT | wall | user CPU | RSS |
|---|---|---|---|---|---|---|---|---|---|
| cpu | 4 | 339 | **3110** | 836 | 3947 | **76.0x** | 4.38s | 17.87s | 1031 MB |
| cpu | 6 | 362 | 3588 | 956 | 4544 | 66.0x | 4.98s | 27.55s | — |
| cpu | 8 | 370 | 3622 | 1056 | 4678 | 64.1x | 5.14s | 35.58s | — |
| cpu | 10 | 379 | 4808 | 1095 | 5903 | 50.8x | 6.36s | 50.84s | 1031 MB |
| coreml | 4 | 2124 | 3978 | 893 | 4871 | 61.6x | 7.26s | 22.42s | 1098 MB |

要点：

1. **CoreML 对 SenseVoice int8 没有速度优势**：同为 4 线程，300s 解码 3.98s vs CPU 3.11s；加载耗时 2.1s vs 0.34s（每集至少多 ~1.7s；若按“每个视频单独起进程”的现有流程，8 集多 ~14s）。
2. **输出不是 bit-exact**：90s 样本 `diff out_cpu_10_vad.txt out_coreml_4_vad.txt`：
   ```
   < 大家还有多久考试啊，可以发到弹幕上。
   > 大家还有多久考试啊？可以发到弹幕上。
   < 这章的内容其实很少，但是重点是在第一个求极限这里。
   > 这张的内容其实很少，但是重点是在第一个求极限这里。
   ```
   （字符数同为 527，仅标点/同音字微小漂移；对“需要严格复现校对基准”的流水线是额外变量。）
3. **线程数越多反而越慢**：M4 是 4P+6E，`THREADS=10` 把 6 个 E 核拉进来做同步屏障，300s 只有 50.8x；`THREADS=4` 达到 76.0x，且只占 ~4.1 核（user 17.87s / wall 4.38s），`THREADS=6` 66x。90s 小样本同样呈现 t=6 (59.2x) > t=8 (57.3x) > t=10 (52.5x)。V1 全片实测 53–64x 与 t=10 一致。
4. VAD 本身占转写墙钟约 **18–23%**（300s: 0.84–1.10s / 3.95–5.90s；90s: 0.30s / 1.69s），但不是靠 CoreML 能解决的（VAD 仍是 `provider:'cpu'`、4 线程）。
5. 两次 90s 样本噪声约 ±5–8%，300s 样本排序（4 > 6 > 8 > 10）与 90s 一致，方向可信；**上线前仍建议用一整集做 A/B 确认**（现有 V1 全片 53–64x）。

**若一定要 GPU/CoreML 做 ASR**：
- 当前 npm 包（1.13.8）已含 CoreML，不必为“开启 CoreML”自行编译；若要 `MLComputeUnits` / `ModelFormat=MLProgram` / `ModelCacheDirectory` 等选项，需要 ≥ 含 PR #4353 的 sherpa-onnx（官方文档说 v2.0.3 以前没有）并自己编译/打包 Node addon，收益未知。
- 可尝试但未验证的假设：SenseVoice **fp32** 模型（仓库里有非 int8 版，约 900MB 级）没有 `MatMulInteger/DynamicQuantizeLinear`，CoreML 分区覆盖可能更好；代价是下载+内存翻倍。**不建议**在没有实测前写进文档结论。
- 如果产品上必须“用 GPU 转写”，更现实的路线是换引擎（如 whisper.cpp Metal / mlx-whisper），但中文术语/数学公式识别质量要重新校对，不在本次范围。

---

## 2. ffmpeg / VideoToolbox（证据 + 实测）

### 2.1 版本与可用编码器

```
$ ~/.local/bin/ffmpeg -hide_banner -version | head -1
ffmpeg version 9.1-https://www.martin-riedl.de
$ ~/.local/bin/ffmpeg -hide_banner -encoders | grep -Ei 'videotoolbox|hevc|h264|prores'
 V....D libx264              libx264 H.264 / AVC ...
 V....D libx264rgb ...
 V....D libopenh264          OpenH264 ...
 V....D h264_videotoolbox    VideoToolbox H.264 Encoder (codec h264)
 V....D libx265              libx265 H.265 / HEVC ...
 V....D hevc_videotoolbox    VideoToolbox H.265 Encoder (codec hevc)
 VF...D prores               Apple ProRes
 VF...D prores_aw ...
 VFS... prores_ks ...
 V....D prores_videotoolbox  VideoToolbox ProRes Encoder (codec prores)
```

- 配置为静态构建（`--enable-libx264 --enable-libx265 --enable-libvmaf --enable-libass --enable-libfreetype ...`）；`-buildconf` 在本构建不存在（退出码 1），用 `-version` 的 configuration 行即可。
- `h264_videotoolbox` 选项（`-h encoder=h264_videotoolbox`）：`-profile` `-level` `-coder` `-a53cc` `-constant_bit_rate` `-allow_sw`(默认 false) `-require_sw` `-realtime` `-prio_speed` `-power_efficient` `-spatial_aq` `-max_ref_frames`；没有 `-preset`/`-crf`。
- `hevc_videotoolbox` 选项类似，另有 `-alpha_quality`，profile 可取 `main/main10/main42210/rext`。
- 硬件真实性：`-loglevel verbose` 输出 `Stream #0:0 -> #0:0 (h264 (native) -> h264 (h264_videotoolbox))`；不带 `-allow_sw 1` 也能正常编码（30s 测试产出 3,610,564 B）。是否 `-allow_sw 1` 只表示允许软件回退，不是强制软件。

### 2.2 `ass` 滤镜兼容性

- 实测 `ffmpeg ... -vf "ass=$ASS" -c:v h264_videotoolbox -b:v 5M -allow_sw 1 ...` 与 hevc 版本均 `rc=0` 正常出片（见 2.3）。滤镜图在 CPU 上由 libass 渲染成帧，再交给 VideoToolbox 编码，**滤镜链本身不受硬件编码器限制**；但也因此 `-c:v copy` 仍不可用。
- verbose 日志出现反复的字体告警：`[Parsed_ass_0] Error opening font: '/System/Library/PrivateFrameworks/FontServices.framework/Resources/Reserved/PingFangUI.ttc', 0`（`make_final.mjs` 默认 `PingFang SC`；V1 抽帧看起来正常，说明有 fallback，但值得在 V2 用 `ASS_FONT` 显式测试/固定字体，避免不同 macOS 版本回退到不同字形）。
- 时间戳注意：测试用的是 `-ss 600 -i input.mp4 -t 6/60 -vf ass=...`（输入 seek，输出时间轴从 0 开始）；这种方式下 ASS 事件时间（600s+）与帧 PTS 可能错位，字幕不一定出现在测试片段里。**正式烧录仍用 SKILL.md 的 `-i input.mp4 -vf "ass=标题.ass"`（从头解码）**；若要只烧一段做对比测试，用 `-ss 600 -i input.mp4 -copyts -to 608 -vf "ass=..."` 或把 ASS 截取为从 0 开始，抽帧核对字幕确实出现。

### 2.3 实测：60s 片段（p01 的 600s–660s，1620x1080@30fps，H.264 源 170 kbps + AAC 86 kbps）

输入：`~/Documents/视频字幕/高数上_p01_极限与连续_字幕/工作文件/input.mp4`  
ASS：`~/Documents/视频字幕/高数上_p01_极限与连续_字幕/高数上_p01_极限与连续.ass`  
输出在 `$TMP/c_*.mp4`，`/usr/bin/time -l` 的 wall/user/sys：

| 方案 | wall | 速度 | ffmpeg user+sys CPU | 输出大小 |
|---|---|---|---|---|
| libx264 `-preset veryfast -crf 21`（当前 V1 基线） | **2.17s** | **27.6x** | 16.15+1.27 = 17.42s（~803%） | **2,071,021 B (2.07 MB)** |
| h264_videotoolbox `-b:v 5M -allow_sw 1` | 6.94s | 8.6x | 9.33+0.41（~140%*） | 12,189,731 B (12.2 MB) |
| h264_videotoolbox `-b:v 2M -allow_sw 1` | 6.91s | 8.7x | 8.90+0.36（~134%*） | 10,875,001 B (10.9 MB) |
| h264_videotoolbox `-q:v 60 -allow_sw 1` | 6.59s | 9.1x | 8.38+0.34（~132%*） | 6,908,737 B (6.91 MB) |
| hevc_videotoolbox `-q:v 60 -allow_sw 1 -tag:v hvc1` | 7.16s | 8.4x | 9.39+0.42（~137%*） | 6,811,761 B (6.81 MB) |

\* ffmpeg 自身 rusage；`VTEncoderXPCService` / `VTDecoderXPCService` 是独立 XPC 进程，系统总 CPU 还要再加一点（压测时 `ps` 里各约 5.7%）。所有命令音频统一 `-c:a aac -b:a 160k -movflags +faststart`。

结论与解释：

1. **本批视频是“课件/板书”型静态画面**：输入视频平均仅 170 kbps，libx264 `veryfast crf21` 只需 ~115 kbps、8 核并发 800% CPU 就能跑到 27.6x；VideoToolbox 在 1080p30 下吞吐约 250–270 fps（8.4–9.1x），但每个静态帧也要走完整 VT 会话，速度反而只有 x264 的 1/3，且码率/质量档位下体积是 x264 的 **3.3–5.9 倍**（HEVC q60 也是 6.8MB）。
2. VT 的价值在“**低 CPU 占用**”（~130–140% vs ~800%），不是“更快”。如果后续把烧录和转写并行，VT 可减少 CPU 抢占，但会牺牲体积；是否值得要做整集 A/B。
3. 这只是一个 60s 样本（在静置且低负载时测得；x264 结果与 V1 全片 24–28x 一致，可信）。手写推导/翻页更频繁、或更高帧率的视频上 VT 与 x264 的差距可能缩小，需按内容实测。
4. 音频：源是 AAC 86 kbps，现在硬字幕命令重新编码成 AAC 160 kbps（多耗 CPU、体积变大、还多一次有损转码）。建议改用 `-c:a copy`（mp4 容器支持 AAC 拷贝，且与 `-movflags +faststart` 兼容）；抽 `ffprobe` 确认音轨为 `aac` 且时长不变。

**建议的 VideoToolbox 参数（备选，不设为默认）**：
- H.264：`-c:v h264_videotoolbox -b:v 2M -maxrate 3M -bufsize 6M -allow_sw 1 -prio_speed 1 -realtime 1`（若追求更小体积试 `-q:v 60`；`-realtime 1 -prio_speed 1` 可降延迟/提速但可能降画质，本次未单独计时）
- HEVC：`-c:v hevc_videotoolbox -q:v 60 -allow_sw 1 -tag:v hvc1`（`hvc1` 保证 QuickTime/Safari/iPhone 兼容；HEVC 在部分旧设备/Windows 播放器兼容性差）
- `-allow_sw 1` 可保留作为无硬件编码器时的回退；不要用 `-c:v copy` 配滤镜。

**如何验收质量/体积（V2 落地时必跑）**：
1. 体积与画质：对同一集分别生成 libx264 版与 VT 版，`ffprobe -v error -show_entries format=duration,size,bit_rate -of default=nw=1` 比大小/码率；VMAF（本 ffmpeg 有 `--enable-libvmaf`）：
   ```
   ~/.local/bin/ffmpeg -hide_banner -ss 600 -t 60 -i input.mp4 -ss 600 -t 60 -i out.mp4 \
     -lavfi "[0:v]settb=AVTB,setpts=PTS-STARTPTS[a];[1:v]settb=AVTB,setpts=PTS-STARTPTS[b];[a][b]libvmaf=n_threads=8:log_fmt=json:log_path=vmaf.json" -an -f null -
   ```
   （**未实测此条 VMAF 命令**；本次试 `ssim` 统计与 `stats_file` 时 ffmpeg 9.1 没有输出汇总行，原因未查明——不要把质量数字写进文档，除非你自己跑通并记录。可换成抽 3–5 帧肉眼对比 + `vmaf.json` 的 `pooled_metrics.vmaf.mean`。）
2. 速度/CPU：`/usr/bin/time -l` 记 wall 与 user+sys，同时 `ps` 看 `VTEncoderXPCService`；连续 2 次取第 2 次（排除首次初始化）。
3. 正确性：`ffprobe` 看 codec_name、pix_fmt、时长、音轨；抽帧确认字幕字形、位置（与 V1 同帧对比）；`-c:a copy` 时确认音频时长/帧数一致。

---

## 3. V2 其他可落地改进（按收益排序）

### 3.1 ASR 线程调优 + 多进程并行（收益确定，改动小）

- 证据：`transcribe.mjs` 当前 `THREADS = Number(process.env.THREADS || Math.min(10, availableParallelism()))` → M4 上 =10。300s 同音频：t=4 76.0x、t=6 66.0x、t=8 64.1x、t=10 50.8x；t=4 只用 ~4.1 核。V1 全片 t=10 为 53–64x。
- 建议：默认改为 `Math.min(6, availableParallelism())`（保守）或 `Math.min(4, ...)`（更快、留余量），环境变量仍可覆盖。**必须用整集 A/B 验证**：把某集 `工作文件` 复制到 `$TMP/asr_ab/`，分别 `THREADS=4/6/10 node .../transcribe.mjs >/dev/null`，比较 `done: ... wall` 与 `cmp segments.json`（t=8/10 分钟级的全片结果最能说明问题）。
- 多集并行：一个进程 t=10 已吃满 8 核但只有 ~51–58x；改成 **2 个进程各 THREADS=4** 跑两集，理论聚合 ~2×（每进程 4 核，共 8 核），内存每进程约 1.03–1.10 GB（实测 RSS），16 GB 可承受 2–3 个。验证：同时起两个 `THREADS=4` 进程跑两个不同工作目录（各自 cwd 含 audio16k.wav），比较“两个总 wall” vs 串行 `THREADS=4` 之和；再检查两路 `segments.json` 文本与单进程一致。多于 2 个进程时 E 核/内存/带宽会开始拖累，不推荐 4 个以上。
- VAD：占转写约 18–23%。参数（`threshold 0.5, minSilenceDuration 0.35, minSpeechDuration 0.25, maxSpeechDuration 18, windowSize 512`）属于常规 Silero 默认附近，不建议盲调；若想省时间，可试 `SEG=24` 减少段数（大模型单段 ≤30s 风险需看截断/漏字），或 `minSilenceDuration: 0.5` 减少碎段；必须比对 `segments.json` 段数、总字数与抽样文本，不算高优先级。
- 模型加载复用：单进程单集时 load 仅 0.34–0.38s（<1%），可不做；若做“批量转写脚本”，可在同一 Node 进程里只 `new OfflineRecognizer`/`new Vad` 一次，对每集重置 VAD 状态（`detector.reset()` 之类 API 需查 sherpa 文档，未验证存在；不确认就别用），收益预计 <3s/8 集，低优先级。

### 3.2 校对（主要墙钟瓶颈）+ 流水线重叠（收益最大）

- 规模：8 集共 **41 个 chunk**（`make_final` 的 `files`：p01=6, p02=5, p03=5, p04=5, p05=6, p06=5, p08=4, p07=5），`PER=200` 行/块；subagent 上限 8 → 至少 6 波。每集 4–6 块，单集恰好 1 波内，但 8 集**串行**就变成至少 8 波。
- 现状耗时（`~/Documents/视频字幕/处理阶段.log`）：8 集总时长 15,941s（4h25m41s）。转写合计 280s（56.9x，单集 27–41s）；硬字幕 7 集已知 85+76+63+80+89+76+74=543s（约 25.7x；p07 也在 20:35–20:36 之间完成，未进 `BURN` 行），软字幕 0–1s/集，`MAKE` 0s。即本地计算总计约 15 分钟，但从 20:09 到 20:36 墙钟约 26 分钟——**大量时间在等校对 subagent 的 LLM 返回，此时本地 CPU 基本空闲**。
- 监测日志 `~/Documents/视频字幕/监测记录/20261227-201718_高数上8集.log`：108 个 10s 采样，load1 均值 11.1、峰值 22.2；`限速 100%` 全程（无降频）；ffmpeg 占 ~700–830% CPU（如 20:17:18 `ffmpeg 741.9%`、20:17:49 `ffmpeg 806.5%`）；`mediaanalysisd` 在 37/108 个采样里出现且吃 110–195% CPU（新生成 mp4 触发系统后台索引，干扰测量；V2 压测时应避开或接受此噪声）。
- 建议流水线（V2 编排层改动，脚本本身基本不用改）：
  1. 先连续/2 路并行转写所有集（~2–4 分钟），产出各集 `chunks/`；
  2. 把**所有就绪 chunk 放进一个全局队列，始终保持 8 个 subagent 在跑**（41 块 ≈ 6 波，而不是 8 集串行各 1 波）；
  3. 一旦某集 `fixed/chunk*.txt` 齐了，立刻 `node make_final.mjs` + 软字幕 + **硬字幕烧录（63–89s，纯本地 CPU）**，让这段本地计算与其余集正在等待 LLM 的校对重叠；
  4. 烧录不要与转写并行抢核（ASR 是吃满 CPU 的短任务，转写优先）；烧录与“等 LLM”重叠几乎免费；
  5. 讲解笔记最后批量做。
  - 预期：墙钟下限从“校对等待 + 8×烧录(≈10min)”变成“校对等待(≈4–6 波) + 尾集烧录(~1.5min)”，可省约 8–10 分钟；若每集校对等待本身 >2 分钟，收益更明显。
- 若还想压缩校对本身：增大 `PER`（如 300 行/块 → 28 块 → 4 波）能少 2 波、少重复术语表 token，但单 subagent 输出更长、截断/漏改风险变大，且 harness 上限 8 不变；建议先只做“全局队列+重叠”，`PER` 改动需做漏改率对比。用更快模型/减少轮次不在本地脚本范围，但收益最直接。

### 3.3 模型下载（一次性成本，但 21 分钟太差）

- 证据（`scripts/setup.sh`）：`fetch_asset` 用单条 `curl -fL --connect-timeout 8 --speed-time 30 --speed-limit 10000 --retry 1 --retry-delay 2 -o "$tmp" "$base/$repo/resolve/$rev/$file"`，**没有 `-C -` 断点续传**，失败/超时就从 0 重下；先下 239,233,841 B 的 `model.int8.onnx`，成功后串行下 `tokens.txt`(315,894 B)、`silero_vad.onnx`(1,807,522 B)。`npm install` 与模型下载也是串行。
- 用户实测 hf-mirror 单连接 228 MB 用 21 分钟 → 平均 239,233,841 B / 1260s ≈ **190 KB/s (1.5 Mbps)**。按此速率，换 8 连接（若限速是按连接而非按 IP）可 ~2.6 分钟，16 连接 ~1.3 分钟——**需实测确认镜像是否按连接限速**，但至少要加断点续传与并行分片。
- 建议：
  1. 首选 `aria2c -x16 -s16 -k1M --continue=true --file-allocation=none -d <dir> -o <file> <url>`（若系统没有 aria2c，用 `curl -C -` 至少支持续传；或 Node 脚本按 Range 分片并发 + 合并；或 `pip`/`hf` 的 `hf_transfer`）。
  2. 完成后校验 `sha256`（写死模型文件的 hash），失败重试单分片而不是整文件。
  3. `setup.sh` 中 `npm install` 与模型下载并行；`tokens.txt`/`silero` 可和主模型并发下。
  4. 发布侧：把模型打进 skill 离线包/单独 release 资产（GitHub Release 或镜像），或先查本机缓存/`~/.cache` 再下载；对反复在新机器装环境的用户，这是唯一能把 21 分钟降到 0 的办法。
  5. 提醒：hf-mirror 属于第三方镜像，固定 `SV_REV`/`VAD_REV` + sha256 校验能防内容漂移。

### 3.4 烧录命令小改（零风险）

- 硬字幕：`-c:a copy` 替代 `-c:a aac -b:a 160k`（源音轨已是 AAC 86 kbps，实测 `ffprobe` 输出 `codec_name=aac`）。节省音频重编码时间与 ~0.5–0.7 MB/分钟体积。
- 保留 `libx264 -preset veryfast -crf 21 -movflags +faststart` 作为默认。`-tune stillimage`/`-preset superfast` 可在静态课件上测试（可能再快一点、略大），但需同样做抽帧/VMAF 验收，未实测前不写死。
- `-vf "ass=..."` 字体：显式 `ASS_FONT` 固定为系统确实可加载的字体（当前日志有 `PingFangUI.ttc` 打不开的告警，虽然 V1 抽帧正常，说明发生了 fallback）；在 V2 文档中把它列为已知告警。
- 若决定提供 VT 模式：做成环境变量开关（如 `BURN_ENCODER=vt`），不要静默替换默认；默认仍 x264。

### 3.5 监测/文档侧

- 本次压测被并行 ffmpeg（790% CPU，load1 到 22）严重污染，第一次 CoreML 数据（cpu:10 只有 7.5x）全部作废；V2 文档中的性能数字务必注明：单任务独占、AC 电源、`mediaanalysisd` 是否在跑、样本时长、热身后的数字。仓库里已有 `~/.local/bin/video-monitor` 可继续沿用；建议基准测试时先 `pgrep -fl ffmpeg` 并等其结束。
- 若要把结论写进 GitHub 文档，建议以“结论 + 复现命令 + 环境”呈现，并明确 CoreML 的**配置选项在 1.13.8 不可用**（见 1.5），避免读者照抄官方 FAQ 的 `coreml.config` 以为能设 `MLComputeUnits`/缓存。

---

## 4. 建议的 V2 落地顺序

1. **P0（当天可做，需整集验证）**：`THREADS` 默认降为 4 或 6；批量转写脚本支持 2 进程并行（各 4 线程）；硬字幕 `-c:a copy`。
2. **P0（编排）**：全局 8 并发校对队列 + 校对等待期间重叠烧录/软字幕（按集完成即触发）；记录各阶段时间戳（已有 `处理阶段.log` 可复用）。
3. **P1**：`setup.sh` 下载改并行分片+续传+sha256；`npm install` 与模型下载并行。
4. **P1**：`references/troubleshooting.md` / SKILL.md 增加“macOS 硬件加速说明”：CoreML `provider:'coreml'` 可传但默认不用（实测无益）；VideoToolbox 编码器可用、参数与实测取舍；明确“不要为了 GPU 而换 VT 默认”。
5. **P2（可选实验）**：SenseVoice fp32 + 新版 sherpa-onnx CoreML 选项（`MLComputeUnits=CPUAndNeuralEngine`、`MLProgram`、`ModelCacheDirectory`）做二次评估；`PER=300` 校对块大小；`-tune stillimage`/VT 模式开关。

---

## 5. 证据文件与复现命令索引（均在 `$TMP`）

| 文件 | 内容 |
|---|---|
| `$TMP/probe_coreml.mjs` | 分别用 coreml/cuda/cpu 创建 recognizer 并解码 1s，观察上扬/回退日志 |
| `$TMP/bench_asr.mjs` | 用法 `node bench_asr.mjs <provider> <threads> <secs> vad`，输出 JSON（load/decode/vad/xRT/segs/chars），文本写 `out_<provider>_<threads>_<mode>.txt` |
| `$TMP/prof_probe.mjs` + `prof_coreml.config` / `prof_cpu.config` | 通过 `provider:"coreml:$PWD/prof_coreml.config"` 打开 ORT profiling |
| `$TMP/prof_coreml_2026-12-27_20-35-49_090.json`、`prof_cpu_2026-12-27_20-36-01_433.json` | ORT profile（287 个 CoreML kernel 事件 vs CPU-only） |
| `$TMP/c_x264.mp4`、`c_vt_h264_b5M.mp4`、`c_vt_h264_b2M.mp4`、`c_vt_h264_q60.mp4`、`c_vt_hevc_q60.mp4`、`vt_probe.mp4` | 60s/30s 烧录对比样片；`time_*.err` 为 `/usr/bin/time -l` 原始输出 |
| `$TMP/out_cpu_10_vad.txt`、`out_coreml_4_vad.txt` | 90s ASR 文本差异对比 |

关键原始数据：
- `~/Documents/视频字幕/处理阶段.log`（各集 TRANSCRIBE/BURN/MAKE 耗时）
- `~/Documents/视频字幕/监测记录/20261227-201718_高数上8集.log`（10s 采样：load、限速、ffmpeg/node 占比）
- `~/.local/bin/ffmpeg`（9.1，martin-riedl 静态构建）；`~/.local/bin/ffprobe`
- `~/.config/opencode/skills/lecture-video-subtitles/{SKILL.md,scripts/transcribe.mjs,scripts/make_final.mjs,scripts/setup.sh,node_modules/sherpa-onnx-node,node_modules/sherpa-onnx-darwin-arm64}`
- 官方来源：`https://k2-fsa.github.io/sherpa/onnx/faqs/coreml-provider-config.html`；`https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/v1.13.8/sherpa-onnx/csrc/session.cc`；`https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/v1.13.8/harmony-os/SherpaOnnxHar/sherpa_onnx/src/main/cpp/non-streaming-asr.cc`；ONNX Runtime CoreML EP 文档 `https://onnxruntime.ai/docs/execution-providers/CoreML-ExecutionProvider.html`
