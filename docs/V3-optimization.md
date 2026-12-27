# V3 共同优化与公平基准方案（macOS M4 + Linux Ultra 7 255HX）

> 日期：2026-12-28  
> 依据：`lecture-video-pipeline` 的 Mac M4 V1 基线、Linux Ultra 7 255HX 基准分支（`benchmark-linux-ultra7-255hx-2026-12-27`）以及两轮实战数据。  
> 目标：Mac 端和 Linux 端用**同一套测试口径**，各自调出当前机器最优配置，同时保留按有效核归一化的公平对比，避免把“核数多”误读成“架构快”。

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
   - 候选筛选：先用 60s 片段或 p08 一集做一轮，取前 2 名再全量 8 集；
   - 目的：Linux 20 核不要 4 个 ffmpeg 各开 20 线程（约 80 线程，load 峰值 53–56，严重过订阅）；候选如 `2 workers × -threads 8`、`3 workers × -threads 6`、`4 workers × -threads 5`。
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
4. **重复方式**：每项配置至少做 2 次热身+测量中的第 2 次；关键对照（V1/V2 烧录、workers/threads 候选）用 **ABBA 交错 3 轮取中位数**，避免温度/频率漂移。
5. **计时器统一**：跨平台脚本用 Python `subprocess.Popen` + `os.wait4(pid, 0)` 拿每个子进程独立的 wall/user/sys/maxrss（不依赖 Linux 专用 `/usr/bin/time -f` 或 macOS `/usr/bin/time -l` 格式差异）；并发任务按子进程 rusage 汇总，同时计算 `effective_cores = (user+sys)/wall`。
6. **结果口径**：
   - 榜 A（体验）：各自最优配置的总本地时间、各阶段时间；
   - 榜 B（公平）：固定 `1×T4 ASR`、`1 burn auto` 等配置 + 每有效核归一化（xRT / effective_cores）；
   - 单独列出 LLM 校对/下载/笔记，不计入本地 CPU 基准。

## 4. V3 实验矩阵（按顺序执行）

### Phase 0：小样本校准（约 15 分钟/平台）
- 用 p08（23:47）单集：
  - ASR：单进程 `T=4,6,8,10`（各 1 次，第 2 次取稳定值）；批量模式另用 3 个短集跑 `workers=2/3/4 × T=4`；
  - 烧录：跑 **workers {1,2,4} × threads {auto,4,6,8} × tune {off,on}** 中筛选 8–12 个组合（先去掉明显过度订阅的组合），记录 wall/CPU/大小。

### Phase 1：整批 8 集确认
- 每平台各取：
  - 最优 ASR 批量配置（预计 Mac `2×T4`；Linux `3×T4`），完整 8 集跑 2 次取中位数；
  - 最优烧录配置，完整 8 集跑 ABBA（V1 vs V2 音频策略至少两轮交叉）；
  - 记录所有产物大小、时长、codec、抽帧/关键帧，必要时抽样 VMAF。

### Phase 2：报告
- 生成 `bench-v3/report.md` + `results.csv` + `stages.csv` + `monitor.csv` + `env.json`；
- 报告必须包含：环境、每配置 n 次/中位数、榜 A、榜 B、温控/降频、失败/异常说明；禁止用不同批次/不同口径直接宣称倍数。

## 5. V3 交付脚本规格（待实现）

- `scripts/benchmark-v3.py`（跨平台 Python3，无第三方依赖）：
  - 自动识别 macOS/Linux，读入视频目录与输出目录；
  - 子命令：`env`（写 env.json）、`asr-pilot`、`asr-full --workers N --threads N`、`burn-pilot`、`burn-full --workers N --threads N --tune stillimage --audio copy|aac160`、`report`；
  - 每个子进程用 `Popen`+`os.wait4` 计时；并发时逐进程收集后汇总；
  - 产物目录结构：`bench-v3/<platform>/<profile>/...`，原始命令写入 `commands.log`，可复现；
  - ASR 配置校验：相对 V1 对照检查 `segments.json` 或输出文本一致性；烧录校验时长/音轨/视频编码/字幕抽帧。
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
