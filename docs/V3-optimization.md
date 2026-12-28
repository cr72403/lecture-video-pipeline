# V3 共同优化与公平基准方案（macOS M4 + Linux Ultra 7 255HX）

> 日期：2026-12-28  
> 依据：`lecture-video-pipeline` 的 Mac M4 V1 基线、Linux Ultra 7 255HX 基准分支（`benchmark-linux-ultra7-255hx-2026-12-27`）以及两轮实战数据。  
> 目标：Mac 端和 Linux 端用**同一套测试口径**，各自调出当前机器最优配置，同时保留按有效核归一化的公平对比，避免把“核数多”误读成“架构快”。
>
> **修订（2026-12-28，执行前评估）**：① 旧 Mac/Linux 输入不是同一批文件（Linux 重新下载仅 p03 字节一致；Mac V2 84.6x 来自另一批 9 集），V3 只认同批 8 集并记录 SHA256，旧数字只作历史参考；② 统一烧录矩阵为 `workers {1,2,3,4} × threads {auto,4,6,8,10} × tune {off,stillimage}`，显式线程同时加在解码输入前与编码输出侧；③ Phase 0 批量试点需用 **4 个短集**才能区分 workers=2/3/4；④ 明确重复口径：ASR 单进程扫描每档 2 次取中位，烧录首轮矩阵各 1 次，入围配置交错重复 3 次，完整 8 集最优配置 ×2；⑤ `-tune stillimage` 必须通过 SSIM/体积验收才保留；⑥ 完整轮不做昂贵 ABBA，音频 `copy` vs `aac160` 在 60s 试点夹上交错对比；⑦ 软件版本按实际记录，不强行宣称同版；⑧ 详细计划、验收清单与结果见 `docs/V3-plan.md` 与 `bench-v3/linux/BENCH-V3-REPORT.md`。

## 0. 一页结论

| 项目 | 当前认识 | V3 要做什么 |
|---|---|---|
| ASR（SenseVoice int8 + Silero VAD） | Mac V1 单进程 `THREADS=10` 56.9x；M4 上 `T=4` 实测最快，2 进程 × T4 聚合 84.6x。Linux 20 核 `2×T7` 132.54x（18.71 有效核，每有效核约 7.1x），`3×T4` 147.09x；单进程 T20 暴跌到 26.8x | 统一“每进程 4 线程 + 多进程”为主候选；按物理核自动给 worker 数上限 3；保留单进程 T 扫描确认每台机器最优 |
| 硬字幕烧录 | Mac 单路 x264 25.5x（~7.2 核）；Linux 4 路 18.87x，单路也只有 ~14x，Linux 烧录占本地耗时 87%，是最大瓶颈 | 主攻 `workers × -threads` 矩阵与 `-tune stillimage`；修复 Linux x264 线程过订阅；不做未经证实的硬件编码默认替换 |
| 音频 | `-c:a copy` 使 V2 输出比 V1 小 21.6%（450.15MB vs 573.91MB），验证有效 | V3 默认 `-c:a copy`；保留 `aac 160k` 仅作 V1 对照 |
| V1 vs V2 烧录异常 | Linux V2 烧录比 V1 慢 9.5%，但两者仅差音频编码，不合常理 | V3 对 V1/V2 烧录做 ABBA 交错重复取中位数，禁止用单次结果下结论 |
| 总时间 | 当前 V1 本地总时间：Mac 910s vs Linux 973.5s（Mac 快 6.9%）；口径差异多 | V3 同时报两榜：A) 各自最优配置的真实总时间；B) 固定配置 + 按有效核归一化 |

## 1. 当前基线（V3 的对照）

### 1.1 机器与软件口径

| 项 | macOS（MacBook Air M4） | Linux（Legion Y7000 IAX10） |
|---|---|---|
| CPU | Apple M4，10 核（4P+6E） | Intel Core Ultra 7 255HX，20 核 20 线程 |
| 内存 | 16 GB | 14.5 GiB 可用 |
| 系统 | macOS arm64 | Ubuntu 26.04.1，内核 7.0.0-48 |
| Node / ffmpeg | Node v26.15.1 / ffmpeg 9.1（martin-riedl 静态） | Node v22.22.1 / ffmpeg 8.0.1-351 |
| ASR 模型 | SenseVoice int8 + Silero VAD，sherpa-onnx-node 1.13.8 | 同左（SHA256 与 setup.sh 一致） |
| 测试视频 | 高数上 8 集 BV1J81hBPER4（4h25m41s，旧下载） | 同批 8 集（4h26m） |
| 电源/温控 | 电池/AC 混合（待 V3 统一为 AC） | performance governor；PL1 110W/PL2 168W；最高 86°C，无降频 |

### 1.2 已有结果

- Mac V1：ASR 280s（56.9x），硬字幕 626s（25.5x），本地总时间 910s。  
- Linux V1：ASR `2×T7` 120.30s（132.54x，18.71 有效核），硬字幕 4 路 844.92s（18.87x，17.36 有效核），本地总时间 973.5s。  
- Linux 单路烧录前三集：162.01 / 147.42 / 125.93s（14.3 / 14.3 / 13.6x）vs Mac 85 / 76 / 63s（~27x），说明 Linux 单路也慢约一倍，不只是 4 路并发导致。  
- Linux V2：ASR `3×T4` 108.40s（147.09x，比 Linux V1 +11%）；硬字幕 4 路 925.29s（17.23x，比 V1 慢 9.5%，列为待复核异常）；输出 450.15MB（-21.6%）。

## 2. V3 优化方案（平台共同原则）

### 2.1 ASR 优化

1. **调度模型**：进程池并行整集，不做单进程堆线程。
   - 每进程固定 `THREADS=4`（M4 上 4 线程 78.2x 优于 10 线程 62.3x；Linux 3×T4 优于 2×T7/T8；两平台都验证过“CPU 占满 ≠ 吞吐最高”）。
   - 批量 worker 数：`min(3, max(1, floor(物理核数 / 5)))` —— M4 10 核 → 2；Ultra 7 20 核 → 3；请求集数少时取较小值。不要开 4 个 T4（Linux 4×T4 102.7x 反而低于 3×T4 128.1x）。
   - 单集任务：M4 用 `T=4`；20 核 Linux 单集用 `T=8`（pilot 79.2x）或直接用批量 worker 模式跑多集。
2. **禁止与编码并行**：ASR 吃满 CPU，只和“等 LLM 校对”重叠，不与 ffmpeg 烧录抢核。
3. **单进程扫描**：每个新机器先跑 p08（或 p01 前 300s）单进程 `T={4,6,8,10,12,16,20}` 小扫描，确认拐点，再跑整批。

### 2.2 硬字幕烧录优化（V3 重点）

1. **固定条件**：`libx264 -preset veryfast -crf 21 -movflags +faststart`，V3 默认 `-c:a copy`。  
2. **线程匹配矩阵**（每台机器 pilot 选最优后整批）：
   - workers ∈ {1, 2, 3, 4}
   - 每 ffmpeg `-threads` ∈ {auto(不写), 4, 6, 8, 10}
   - `-tune stillimage` ∈ {关, 开}
   - 候选筛选：统一先用 p08 前 60s 片段（ASS 同时间轴）跑完整 40 组合矩阵，取前 2–3 名再交错重复与全量 8 集；
   - 显式 `-threads N` 同时放在 `-i` 前（解码）和输出侧（编码）；`auto` 不写任何线程参数，保持旧基线口径；
   - 目的：Linux 20 核不要 4 个 ffmpeg 各开 20 线程（约 80 线程，load 峰值 53–56，严重过订阅）；候选如 `2 workers × -threads 8`、`3 workers × -threads 6`、`4 workers × -threads 4`。
3. **Mac 端约束**：同一时刻只烧 1 集（实测 p01+p02 并行从 26x 掉到 17x）；`-threads` 保持默认（先做 1 轮 auto vs 4/6/8 验证）。
4. **硬件编码不默认**：VideoToolbox（Mac）此前更慢更大；Linux QSV 只作为可选实验（若测：同片段比较耗时/体积/VMAF 或抽帧，不达标不进默认）。
5. **验收**：时长误差 <0.1s、H.264+AAC、抽帧字幕正常；对 `-tune stillimage`/preset 改动，抽 5 帧对比并记录体积差异。

### 2.3 流水线编排优化

1. 阶段顺序：抽音频（所有集）→ ASR 批量（进程池）→ build_srt/切块 → 校对（LLM，按全局 chunk 队列 8 并发）→ 每集 fixed 齐全立即 `make_final` + 软字幕 + 硬字幕；硬字幕与其余集 LLM 等待重叠。
2. 烧录并发：Mac = 1 路；Linux = 按 2.2 矩阵选出的最优 workers（预计 2–4 路 + 指定 `-threads`）。
3. 计时与日志：所有阶段写统一 `stages.csv`（stage, episode, config, wall_s, user_s, sys_s, maxrss_kb, effective_cores, xRT, out_bytes），并保留 10s 资源采样 `monitor.csv`。

## 3. 公平对比协议（两平台必须一致）

1. **输入同一性**：8 个 mp4 记录 SHA256；模型 `model.int8.onnx`、`tokens.txt`、`silero_vad.onnx` 记录 SHA256（应与 `setup.sh` 一致）；记录 Node、ffmpeg、sherpa-onnx-node 版本。
2. **软件尽量同版**：V3 建议两平台都用 ffmpeg 9.1 静态构建和同一 Node 主版本（Linux 当前 8.0.1/Node 22，Mac 9.1/Node 26，先各测一次同版 9.1 再决定是否归档旧数据）；至少报告差异。
3. **环境控制**：
   - Mac：接 AC 电源（固定，不再电池混合）；关闭后台索引/同步；可 `caffeinate -dimsu` 防休眠；记录 `pmset -g therm` 限速（应 100%）；
   - Linux：`cpupower frequency-set -g performance`（结束后恢复 powersave）；确认 PL1/PL2 不锁、风扇正常；`uptime`/后台进程 <1 核。
4. **重复方式**：试点夹上有热身；ASR 单进程线程扫描每档 2 次取中位数；烧录矩阵首轮每组合 1 次，入围配置交错重复 3 次；`copy` vs `aac160` 在试点夹上按 A/B 交错（ABBA 6 对）取中位数。完整 8 集：最优配置 ASR 与烧录各 2 次取中位数，榜 B 固定参考各 1 次；若两次差异 >3% 再补 1 次。
5. **计时器统一**：跨平台脚本用 Python `subprocess.Popen` + `os.wait4(pid, 0)` 拿每个子进程独立的 wall/user/sys/maxrss（不依赖 Linux 专用 `/usr/bin/time -f` 或 macOS `/usr/bin/time -l` 格式差异）；并发任务按子进程 rusage 汇总，同时计算 `effective_cores = (user+sys)/wall`。
6. **结果口径**：
   - 榜 A（体验）：各自最优配置的总本地时间、各阶段时间；
   - 榜 B（公平）：固定 `1×T4 ASR`、`1 burn auto` 等配置 + 每有效核归一化（xRT / effective_cores）；
   - 单独列出 LLM 校对/下载/笔记，不计入本地 CPU 基准。

## 4. V3 实验矩阵（按顺序执行）

### Phase 0：小样本校准（约 15–30 分钟/平台）
- 用 p08（1427.8s）单集：
  - ASR 单进程扫描：`T=4,6,8,10`，每档 2 次取中位数；校验不同线程数输出文本一致性；
  - ASR 批量模式：用 4 个最短集（p08,p03,p06,p02）跑 `workers=2/3/4 × T=4`（LPT 长集优先），各 1 次；
  - 烧录：p08 前 60s 片段上跑完整 **workers {1,2,3,4} × threads {auto,4,6,8,10} × tune {off,stillimage}**（audio=copy，共 40 组合，各 1 次，预热 1 次不计）；入围配置交错重复 3 次，并用 `copy` vs `aac160` 交错 ABBA 6 对；记录 wall/CPU/大小/SSIM。

### Phase 1：整批 8 集确认
- 每平台各取：
  - 最优 ASR 批量配置（Linux 由 Phase 0 决定；Mac 参考 `2×T4`），完整 8 集跑 2 次取中位数，并跑榜 B 固定参考 `workers=1 × T=4` 1 次；
  - 最优烧录配置（tune/threads/workers/audio 由 Phase 0 决定），完整 8 集跑 2 次取中位数；榜 B 固定参考 `workers=1 × threads=auto × tune=off × audio=aac160` 跑 1 次；
  - 记录所有产物大小、时长、codec、抽 5 帧对比、SSIM/关键帧；完整轮不再做多轮全量 ABBA（音频差异由试点夹 ABBA 回答）。

### Phase 2：报告
- 生成 `bench-v3/report.md` + `results.csv` + `stages.csv` + `monitor.csv` + `env.json`；
- 报告必须包含：环境、每配置 n 次/中位数、榜 A、榜 B、温控/降频、失败/异常说明；禁止用不同批次/不同口径直接宣称倍数。

## 5. V3 交付脚本规格（`scripts/benchmark-v3.py`，已实现）

- 跨平台 Python3，无第三方依赖；自动识别 macOS/Linux，读入视频目录与输出目录；
- 子命令：`env`（写 env.json）、`asr-pilot`、`asr-full`、`burn-pilot`、`burn-full`、`report`；支持 `--out`、`--videos`、`--ass-dir`、`--skill-dir`、`--ffmpeg`、`--node`；
- 每个子进程用 `Popen`+`os.wait4` 计时（手动 `returncode = os.waitstatus_to_exitcode(status)`，不重复 wait），并发时逐进程收集后汇总；`ru_maxrss` 统一换算为 KB；
- 产物目录结构：`bench-v3/<platform>/<profile>/...`；环境/输入/模型 SHA256 写入 `env.json`，原始命令写入 `commands.log`，完整阶段写 `monitor.csv`（1s 采样）；
- ASR 校验：各配置 `segments.json` 段数/文本哈希/拼接文本对比；烧录校验：时长、H.264+AAC、文件大小、可选抽帧/SSIM。
- 现有 `scripts/benchmark-linux.sh` 与 `LINUX-BENCHMARK.md` 作为 V1 参考保留，不直接删除。

## 6. V3 优化假设与验证目标（先测后写结论）

| 假设 | 依据 | V3 验证方式 | 目标 |
|---|---|---|---|
| Linux 烧录慢主要来自 x264 线程过订阅/调度 | 4 路时 ~80 线程、load 53–56；单路也只有 ~14x | workers×threads×tune 矩阵 | Linux 整批烧录从 844.9s 降到 <700s（视实测） |
| `-tune stillimage`/线程匹配能减少静态课件码率或耗时 | 课程画面为静态课件/板书；待测 | 同片段对比耗时+体积+抽帧 | 不增大体积/不降清晰度下提速 |
| ASR 最优仍是“少线程×多进程” | M4 T4> T10；Linux 3×T4 最高 147x，T20 26.8x | Phase 0/1 复测 | 两平台整批 ASR 达到各自当前已知最好值（Mac 84.6x 参考、Linux 147x） |
| `-c:a copy` 只省体积不明显改变烧录耗时 | V2 体积 -21.6%，但 V2 burn 反而 +9.5% 异常 | ABBA 交错重复 | 差值 <3% 视为同性能；确认体积收益 |

## 7. 明确不做的事

- 不把 VideoToolbox / QSV 当作默认；未经质量与体积验收不启用硬件编码。
- 不用 CoreML/NPU 做 ASR（两版 sherpa-onnx 实测均无收益）。
- 不把 `THREADS` 设成 CPU 核数（过订阅导致吞吐暴跌）。
- 不把 LLM 校对/下载/笔记时间塞进本地 CPU 基准；需要报全流程时单列。
- 不用单次运行、不同时间/电源/软件版本的结果宣判平台胜负。

## 8. Linux V3 实测结果（2026-12-28，Ultra 7 255HX）

> 原始数据与完整表格：`bench-v3/linux/BENCH-V3-REPORT.md`、`report-auto.md`；执行记录：`docs/V3-plan.md`。本轮只完成 Linux 侧，Mac 侧 V3 待运行。

### 8.1 选定配置

| 角色 | ASR | 硬字幕烧录 |
|---|---|---|
| 榜 A（Linux 最优） | `workers=3 × threads=4`（LPT 长集优先） | `workers=1 × threads=10 × tune=stillimage × audio=copy` |
| 榜 B（固定参考） | `workers=1 × threads=4` | `workers=1 × threads=auto × tune=off × audio=aac160` |

### 8.2 完整 8 集结果（同批输入 15944.638 s，`governor=performance`）

| 阶段/配置 | 次数 | 中位壁钟 (s) | 中位 xRT | 有效核 | 备注 |
|---|---:|---:|---:|---:|---|
| ASR `3w×T4`（榜 A） | 2 | 107.52 | 148.31x | 18.18 | CPU busy 91.8–92.5%，最高温 86℃，文本签名 3 轮一致 |
| ASR `1w×T4`（榜 B） | 1 | 219.19 | 72.74x | 6.88 | 每有效核 xRT 10.57 高于榜 A 的 8.16，但用核少、墙钟慢 2.04× |
| 烧录 `1w T10 stillimage copy`（榜 A） | 3 | 739.68 | 21.56x | 7.24 | 输出 440.03 MiB；run2 因 p04 长尾慢 3.44%，补跑 run3 后取中位 |
| 烧录 `1w auto off aac160`（榜 B） | 1 | 739.38 | 21.56x | 8.18 | 输出 573.90 MiB；速度与榜 A 持平，CPU 多约 11.5%、封装峰温 82 vs 76℃ |

- **本地合计（ASR+烧录）**：榜 A 最优 **847.20 s（14 分 07 秒）** vs 同口径榜 B 958.57 s，省 111.38 s（−11.6%）。
- **历史参照**（非同轮控制，不作胜负依据）：旧 Linux V1 973.5 s → 本轮 −13.0%；旧 Linux V2 1042.0 s → −18.7%；旧 Mac V1 910 s 因输入/软件版本不同，不能与本轮直接比较。
- **校验**：烧录 4 轮 ×8 集共 32 个输出全部 H.264+AAC、时长误差 0.0 s；榜 A 三轮输出字节完全一致（461,403,655 bytes）；p01 抽 5 帧（300/800/1300/1800/2200 s）对比旧 V1 无缺字幕/重影，帧级 SSIM 0.9896–0.9947；详见 `bench-v3/linux/frame-check-p01.png`。

### 8.3 对第 6 节假设的验证

| 假设 | 实测结论 |
|---|---|
| Linux 烧录慢主要来自 x264 线程过订阅/调度；目标 844.9 s → <700 s | **部分成立，目标未达成**：`1 worker × T10` 把旧 4 路 844.92 s 降到 739.68 s（−12.5%），旧 V2 925.29 s 则降 20.1%；但未达 <700 s。单路 x264 只需约 7.2 有效核（busy 38%）即达 21.56x 上限，4 路并发 busy 85–91% 反而只有 18.8–19.4x。要再快需另测 QSV/改编码参数，本轮未做。 |
| `-tune stillimage` 可减体积/耗时且不明显降质 | **成立（主要是省体积）**：60 s 矩阵体积约 −2.7%、速度几乎不变；300 s 片段体积 −2.59%、SSIM All −0.05 个百分点；完整输出配合 copy 比榜 B 小 23.3%。 |
| ASR 最优仍是“少线程×多进程”，Linux 整批达当前最好值 ~147x | **成立**：`3w×T4` 完整 8 集 148.31x（18.18 有效核），比 4 短集试点 130.0x 更高，因为 8 集分成 3+3+2 三波减少尾部空闲；完整 8 集上比榜 B `1w×T4` 快 2.04×。 |
| `-c:a copy` 只省体积、不明显改变耗时 | **成立**：300 s ABBA copy 14.10 s vs aac160 14.22 s（+0.8%，噪声内）；完整集体积 440.03 vs 573.90 MiB（−23.3%），且保留源 AAC 85–90 kbps 不二次转码。 |

### 8.4 给 Mac 侧的交接

- 用同一 `scripts/benchmark-v3.py` 在 Mac 上跑 `env → asr-pilot/burn-pilot → asr-full/burn-full → report`；最优配置以 Mac 本机 pilot 为准，不照抄 Linux 参数。
- 比较前先核对 `env.json` 的 `input_sha256` 与本轮是否一致；软件版本（本轮 Linux：ffmpeg 8.0.1 / Node 22.22.1；Mac：ffmpeg 9.1 / Node 26.15.1）差异需在报告中保留。
- 完整命令与交接注意事项见 `bench-v3/linux/BENCH-V3-REPORT.md` 第 7.2 节。
