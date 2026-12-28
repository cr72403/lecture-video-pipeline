# V3 Linux 实测报告（Intel Core Ultra 7 255HX）

- 日期：2026-12-28
- 机器：Legion Y7000 IAX10 / Intel Core Ultra 7 255HX（20 核 20 线程）/ 14.55 GiB
- 脚本：`scripts/benchmark-v3.py`（纯 Python 标准库）
- 原始自动汇总：`report-auto.md`；原始数据：`*.csv`、`env.json`、`monitor.csv`、`validation/`
- 抽帧对比图：`frame-check-p01.png`；源帧：`frame-check/`
- 执行计划与修正口径：`docs/V3-plan.md`；方案：`docs/V3-optimization.md`

## 1. 结论摘要

| 项目 | 实测结果 | 对照 | 结论 |
|---|---|---|---|
| ASR（8 集） | `workers=3 × threads=4`，2 次：壁钟中位 **107.52 s**，**148.31x**，18.18 有效核 | 榜 B 固定 `1 worker × T=4` 1 次：219.19 s，72.74x，6.88 有效核 | 快 **2.04×**（少 111.67 s，−50.9%）；3 次运行文本签名完全一致 |
| 硬字幕烧录（8 集） | `workers=1 × threads=10 × tune=stillimage × audio=copy`，3 次：壁钟中位 **739.68 s**，**21.56x**，7.24 有效核 | 榜 B 固定 `1w × auto × off × aac160` 1 次：739.38 s，21.56x，8.18 有效核 | 速度**持平**（差 0.04%）；优化配置 CPU 占用更低、温度更低，输出 **440.03 MiB vs 573.90 MiB（−23.3%）** |
| 本地合计（ASR+烧录） | 107.52 + 739.68 = **847.20 s（14 分 07 秒）** | 同口径榜 B：958.57 s（15 分 59 秒） | 省 **111.38 s（−11.6%）** |
| 旧记录参照 | — | 旧 Linux V1 973.5 s、旧 Linux V2 1042.0 s | 比旧 V1 快 13.0%，比旧 V2 快 18.7%（历史参照，非同轮对照） |

**结论要点**

1. **ASR 的“少线程、多进程”假设成立**：`3 workers × T=4` 用 18.2 个有效核把 20 核吃到 92%，吞吐 148.3x，达到并略超过 147x 的预期；单进程 `1w×T4` 只用到 6.9 个有效核。
2. **烧录的瓶颈不是“核没用满”，而是单路 x264 的可并行部分有限**：`1w × T=10` 只用 7.2 个有效核、平均 CPU 忙碌 38%，就达到最高 21.56x；堆到 4 路并发虽然把忙碌率抬到 85–91%，吞吐反而降到 18.8–19.4x。旧目标“从 844.9 s 降到 <700 s”**未达成**（实际 739.68 s，降 12.5%）。
3. **`-tune stillimage` 与 `-c:a copy` 是低风险收益**：`stillimage` 在 300 s 片段上体积 −2.59%、SSIM 仅 −0.05 个百分点；`copy` 对速度无显著影响，完整 8 集总体积比 `aac160` 少 **23.3%**（−133.87 MiB），且保留源 AAC 不二次转码。
4. **所有完整输出通过校验**：烧录 4 轮（opt 3 轮 + ref 1 轮）× 8 集 = 32 个文件均 H.264 + AAC，时长误差 0.0 s；opt 三轮输出字节数完全一致；抽 5 帧核对字幕正常。
5. **未做/不能宣称**：Mac V3 未运行；旧 Mac 910 s 是不同输入、不同软件版本的历史记录，**不能据此宣称“Linux 反超 Mac”**。本轮只给出 Linux 最优配置、榜 B 同口径结果与 Mac 复现命令。

## 2. 环境与输入

### 2.1 机器与软件（`env.json`）

| 项 | 值 |
|---|---|
| 系统 | Ubuntu 26.04.1（内核 `7.0.0-48-generic`），x86_64 |
| CPU / 内存 | Intel Core Ultra 7 255HX，20 物理核 / 20 逻辑核；14.55 GiB |
| Python / Node | Python 3.14.4 / Node v22.22.1 |
| ffmpeg / ffprobe | 8.0.1-3ubuntu2（系统包） |
| sherpa-onnx-node | 1.13.8 |
| 模型校验 | SenseVoice int8、tokens、Silero VAD 的 SHA256 均记录在 `env.json`，与 `setup.sh` 一致 |
| 电源（测试期间） | AC 供电（ADP0 online）；`governor=performance`（20/20 CPU）；`no_turbo=0`；`platform_profile=custom`；PL1=110 W / PL2=168 W（当前机型可设上限，非降功耗） |
| 测试后状态 | **已恢复 `governor=powersave`（20/20 CPU）** |

说明：Linux 的 ffmpeg 8.0.1 / Node 22 与 Mac 的 ffmpeg 9.1 / Node 26 版本不同，报告显式记录，不伪称同版。

### 2.2 输入（8 集，同一批文件）

| 集 | 时长 (s) | SHA256 前 16 位 | 源音频 (kbps) |
|---|---:|---|---:|
| p01 | 2312.967 | `f0777f772f883464` | 87 |
| p02 | 2114.181 | `86f0a03b668385f8` | 87 |
| p03 | 1718.976 | `d5f4833c21facbcb` | 86 |
| p04 | 2177.037 | `57bdf70603949d90` | 87 |
| p05 | 2160.180 | `a4cf2f7a7accc902` | 88 |
| p06 | 1877.267 | `642161888793a698` | 90 |
| p07 | 2156.186 | `f6784f399611e5b3` | 85 |
| p08 | 1427.844 | `f6c66135440dab72` | 85 |
| **合计** | **15944.638（4h25m44.6s）** | 完整 SHA256 见 `env.json` | 85–90 |

字幕使用 `/home/cr72403/文档/默认项目/bench-out/p01..p08/*.ass`（SHA256 记录在 `env.json` 的 `ass` 字段）。本轮所有配置使用同一批输入与同一套 ASS。

## 3. 方案修正与口径（执行前评估）

原始 V3 方案已按 `docs/V3-plan.md` 修正后执行，关键点：

1. **输入同一性**：只认同一批 8 集及其 SHA256；旧 Mac/Linux 数据因输入/软件/口径不同仅作历史参照。
2. **烧录矩阵统一**：`workers {1,2,3,4} × threads {auto,4,6,8,10} × tune {off,stillimage}`，试点用 p08 前 60 s（`clip60`，重编码 CRF18 + AAC 128k）；显式 `-threads N` 同时放在解码输入前与输出侧。
3. **试点片差异说明**：`clip60/clip300` 是重编码片段（音频 128k），因此试点中 `copy` 相对 `aac160` 的体积优势只有约 8.5–9.2%；完整输入音频为 85–90 kbps，`copy` 的体积收益在完整集上放大到 **23.3%**。速度结论以同片段 ABBA 为准，体积结论以完整集实测为准。
4. **重复规则**：ASR 单进程每档 2 次取中位；批量试点 1 次；烧录 40 组矩阵各 1 次（预热不计）；入围配置重复；完整 8 集最优配置 ASR/烧录各 2 次，两次差 >3% 时补跑第 3 次；榜 B 各 1 次。
5. **计时与监控**：`Popen + os.wait4` 逐子进程收集 wall/user/sys/maxrss，不重复 wait；`effective_cores=(user+sys)/wall`；1 s 采样 load、CPU 忙碌率、平均频率、温度、风扇。
6. **清理**：`monitor.csv` 首次冒烟测试残留 17 行（09:38:48–09:39:04，与正式 pilot 同名 stage）已剔除，正式 pilot 从 09:39:10 开始；清理后 4761 行，报告只使用清理后的数据。

## 4. 校准阶段（Pilot）结果

### 4.1 ASR Pilot（`asr-pilot.csv`、`asr-pilot-validation.json`、`PILOT-FINDINGS.md`）

单进程 p08（1427.844 s，每档 2 次取中位）：

| 配置 | 中位壁钟 (s) | 中位 xRT | 有效核 |
|---|---:|---:|---:|
| 1w × T=4 | 19.74 | 72.34x | 6.84 |
| 1w × T=6 | 18.15 | 78.65x | 8.76 |
| 1w × T=8 | 16.69 | **85.55x** | 10.66 |
| 1w × T=10 | 17.41 | 82.00x | 12.59 |

4 个最短集批量（p08+p03+p06+p02 = 7138.27 s，LPT，T=4）：

| workers | 壁钟 (s) | 聚合 xRT | 有效核 |
|---:|---:|---:|---:|
| 2 | 55.60 | 128.38x | 13.44 |
| 3 | **54.92** | **129.98x** | 15.65 |
| 4 | 61.68 | 115.74x | 18.38 |

- 所有 11 次 ASR 输出（8 次单进程 + 3 次批量）的文本签名与参考一致（单集 p08 210 段；4 集合计 1052 段）。
- 选定：批量最优 `workers=3, threads=4`；榜 B 固定参考 `workers=1, threads=4`。
- 说明：完整 8 集上的 `3w×T4` 吞吐（148.3x）高于 4 短集试点（130.0x），因为 8 集分成 3+3+2 三波，比 4 集的 2+1+1 更能填满 3 个 worker，尾部空闲更少。

### 4.2 烧录 60 s 矩阵（40 组，`burn-pilot-matrix.csv`，全部 ok）

| workers | 组合数 | 吞吐范围 (xRT) | 该组最佳 | 备注 |
|---:|---:|---|---|---|
| 1 | 10 | 17.45–21.05 | `T=10, off/stillimage` 2.85–2.86 s，约 21.0x | 每任务最快；T≥6 后进入 ~20.8–21.1x |
| 2 | 10 | 20.0–20.6 | `T=4` 约 20.6x | 已经比 w1 最佳低 |
| 3 | 10 | 19.2–19.7 | `T=4` 约 19.7x | CPU 占用 80–87%，吞吐继续下降 |
| 4 | 10 | 18.8–19.2 | `T=4` 约 19.2x | 忙碌率 85–91%，但总吞吐最低（争用） |

- `stillimage` 在 60 s 片段上体积从约 2.034 MiB 降到 1.979 MiB（约 −2.7%），壁钟变化在噪声内。

### 4.3 300 s 复核（`burn-pilot-finalists300.csv`，off，copy）

| 配置 | 壁钟 (s) | xRT | 有效核 | busy | max temp (℃) | max fan (RPM) |
|---|---:|---:|---:|---:|---:|---:|
| 1w×T4 | 16.40 | 18.30x | 4.54 | 23.8% | 74 | 3000 |
| 1w×T8 | 14.00 | 21.43x | 6.63 | 35.5% | 70 | 3000 |
| **1w×T10** | **13.87** | **21.63x** | 7.04 | 38.1% | 70 | 3000 |
| 2w×T4 | 28.67 | 20.92x | 10.55 | 56.5% | 78 | 3200 |
| 3w×T4 | 45.30 | 19.87x | 15.13 | 80.5% | 74 | 3500 |
| 4w×T4 | 61.98 | 19.36x | 16.35 | 86.5% | 77 | 3500 |

完整 12 组见 `report-auto.md`。结论与 60 s 矩阵一致：`1 worker` 吞吐最高；4 路虽“看起来更满”，但仅 19.36x、耗时约 4.5 倍于单路，单位时间产出更低。

### 4.4 单路线程细扫（`burn-pilot-w1fine.csv`，每档 2 次，中位）

| threads | 中位壁钟 (s) | 中位 xRT |
|---:|---:|---:|
| 8 | 14.11 | 21.26x |
| 10 | 13.86 | 21.64x |
| 12 | 13.84 | 21.68x |
| 14 | 13.88 | 21.62x |
| 16 | 13.85 | 21.66x |

T≥10 后进入平台（13.83–13.88 s），选 **T=10**：与 T12/16 差异在 0.05 s 内，线程更少。

### 4.5 音频 ABBA（300 s，`1w×T10, off`，`burn-pilot-abba_*.csv`）

| 顺序 | 配置 | 壁钟 (s) | 输出 (MiB) |
|---|---|---:|---:|
| A1 | copy | 14.36 | 9.815 |
| B1 | aac160 | 14.47 | 10.721 |
| B2 | aac160 | 13.97 | 10.721 |
| A2 | copy | 13.84 | 9.815 |
| 中位 | copy / aac160 | 14.10 / 14.22 | 9.815 / 10.721 |

- 速度差 +0.8%（aac160 更慢），在噪声内；`copy` 不劣于 `aac160`。
- 片段体积 `aac160` 比 `copy` 大 9.2%（切记这是 128k 重编码片段的收益；完整集上 `copy` 总大小比 `aac160` 小 23.3%）。
- 选定 `audio=copy`：保留源 AAC，无二次转码损失，且完整集收益显著。

### 4.6 质量检查（300 s，`1w×T10, copy`，对源 `clip300`）

| tune | 字节数 | 体积变化 | SSIM All | SSIM Y | PSNR avg / Y |
|---|---:|---:|---:|---:|---|
| off | 10,291,620 | 基准 | 0.990349 | 0.987117 | 26.612 / 24.858 |
| stillimage | 10,025,199 | −2.59% | 0.989873 | 0.986949 | 26.607 / 24.855 |

off 与 stillimage 直接互比：SSIM All 0.998149 / Y 0.998907。SSIM 下降约 0.0005（约 0.05% 相对），体积降 2.59%，保留 `stillimage`。

### 4.7 最终选定配置

- **ASR 最优（榜 A）**：`workers=3, threads=4`；**榜 B 固定参考**：`workers=1, threads=4`
- **烧录最优（榜 A）**：`workers=1, threads=10, tune=stillimage, audio=copy`
- **烧录榜 B 固定参考**：`workers=1, threads=auto, tune=off, audio=aac160`

## 5. 完整 8 集结果

### 5.1 ASR 完整 8 集（`asr-full-*.csv`）

| 配置 | run | 壁钟 (s) | xRT | CPU 时间 (s) | 有效核 | busy 平均/峰值 | 峰值 load1 | 平均频 (MHz) | 封装温度 avg/max (℃) | 最高温 (℃) | 风扇 max | 段数 / 文本签名 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| opt `3w×T4` | 1 | 107.280 | 148.63x | 1942.67 | 18.11 | 91.8% / 100% | 18.3 | 3635.8 | 76.8 / 83 | 84 | 4000 | 2379 / `0df2a9f93172b176` |
| opt `3w×T4` | 2 | 107.751 | 147.98x | 1966.82 | 18.25 | 92.5% / 100% | 20.6 | 3623.8 | 78.0 / 84 | 86 | 4000 | 2379 / `0df2a9f93172b176` |
| **opt 中位** | — | **107.516** | **148.31x** | 1954.74 | **18.18** | — | — | — | — | — | — | 一致 |
| ref `1w×T4` | 1 | 219.193 | 72.74x | 1508.20 | 6.88 | 35.0% / 36.4% | 18.9 | 2368.5 | 67.3 / 74 | 74 | 4000 | 2379 / `0df2a9f93172b176` |

- 两次 opt 与 ref 的全部 8 集文本签名一致；`validation.json` 中 `consistency.r2_vs_r1.same=true`，`diff_episodes=[]`。
- opt 相对 ref：壁钟 **2.04×**（219.193 / 107.516），省 111.68 s（−50.9%）；两轮差 0.44%（<3%，无需补跑）。
- opt 总 CPU 时间增加约 29%（1942.7–1966.8 s vs 1508.2 s），换来过半墙钟时间；xRT/有效核为 **8.16**（opt）vs **10.57**（ref）：单进程每核效率略高，但用核太少，整体墙钟远慢。

### 5.2 硬字幕烧录完整 8 集（`burn-full-*.csv`）

| 配置 | run | 壁钟 (s) | xRT | 有效核 | busy 平均/峰值 | 峰值 load1 | 平均频 (MHz) | 封装峰温 (℃) | 传感器最高温 (℃) | 风扇 max (RPM) | 输出 (MiB) | valid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| opt `1w×T10×stillimage×copy` | 1 | 739.681 | 21.56x | 7.24 | 38.1% / 46.2% | 8.2 | 4162.1 | 74 | 74 | 3000 | 440.03 | True |
| opt 同上 | 2 | 765.134 | 20.84x | 7.13 | 38.1% / 43.6% | 8.0 | 4179.3 | 76 | 76 | 3000 | 440.03 | True |
| opt 同上（补跑） | 3 | 738.805 | 21.58x | 7.24 | 37.9% / 39.3% | 12.1 | 4183.5 | 73 | 73 | 3500 | 440.03 | True |
| **opt 中位（3 次）** | — | **739.681** | **21.56x** | **7.24** | — | — | — | — | — | — | **440.03** | True |
| ref `1w×auto×off×aac160` | 1 | 739.382 | 21.56x | 8.18 | 42.7% / 48.8% | 12.3 | 4257.6 | 82 | 82 | 3500 | 573.90 | True |

- **异常与补跑**：opt run2 比 run1 慢 **3.44%**（>3% 阈值，按计划补跑 run3）。差异全部来自 p04：run1 100.758 s、run2 **126.016 s**、run3 100.818 s；其余 7 集三轮差 <0.5%（例如 p01 108.01/108.35/107.22，p08 66.18/66.12/66.20）。run2 当时 CPU busy 与温度正常，未定位到具体外因，按瞬时调度异常处理；补跑 run3 回到 738.805 s，中位数 739.681 s。
- **opt vs ref**：速度差 0.04%（739.681 vs 739.382，统计上持平）；opt 有效核 7.24 vs 8.18（少用约 11.5% CPU 时间），封装峰温 76 vs 82℃，输出从 573.90 降到 440.03 MiB。
- **精确字节数**：opt 三轮每轮均为 **461,403,655 bytes（440.03 MiB）**；ref 为 **601,777,487 bytes（573.90 MiB）**；节省 **140,373,832 bytes（133.87 MiB，−23.33%）**。

#### 分集输出与耗时

| 集 | 时长 (s) | opt 输出 (MiB) | ref 输出 (MiB) | 节省 | opt 单集中位 (s)（3 轮） | ref 单集 (s) | 源/opt/ref 音频 (kbps) | 源/opt/ref 视频 (kbps) |
|---|---:|---:|---:|---:|---:|---:|---|---|
| p01 | 2312.967 | 63.97 | 83.71 | 23.59% | 108.01 | 107.59 | 87 / 87 / 153 | 170 / 137 / 142 |
| p02 | 2114.181 | 57.99 | 75.54 | 23.23% | 97.91 | 97.83 | 87 / 87 / 152 | 160 / 135 / 139 |
| p03 | 1718.976 | 47.29 | 61.85 | 23.53% | 79.65 | 80.51 | 86 / 86 / 152 | 164 / 136 / 142 |
| p04 | 2177.037 | 60.23 | 78.49 | 23.27% | 100.82 | 100.78 | 87 / 87 / 151 | 165 / 137 / 142 |
| p05 | 2160.180 | 59.59 | 77.85 | 23.45% | 100.07 | 99.84 | 88 / 88 / 154 | 160 / 134 / 140 |
| p06 | 1877.267 | 54.90 | 70.37 | 21.99% | 87.07 | 86.92 | 90 / 90 / 154 | 177 / 146 / 152 |
| p07 | 2156.186 | 56.76 | 74.59 | 23.90% | 99.87 | 99.82 | 85 / 85 / 150 | 145 / 127 / 132 |
| p08 | 1427.844 | 39.30 | 51.51 | 23.70% | 66.18 | 66.09 | 85 / 85 / 152 | 170 / 137 / 142 |
| **合计** | **15944.638** | **440.03** | **573.90** | **23.33%** | **739.68** | **739.38** | **85–90 / 同源 / 150–154** | — |

说明：opt 的 `-c:a copy` 直接保留源 AAC 码率（约 85–90 kbps，双声道 44.1 kHz）；ref 的 `-c:a aac -b:a 160k` 实际输出约 150–154 kbps。体积下降主要来自音频（避免低码率源被“升码率重编码”），其次为 `stillimage` 使视频码率下降约 3–8%。

### 5.3 本地总时间与对照

| 口径 | ASR (s) | 烧录 (s) | 本地合计 (s) | 说明 |
|---|---:|---:|---:|---|
| **Linux V3 最优（榜 A）** | **107.52**（2 次中位） | **739.68**（3 次中位） | **847.20（14 分 07 秒）** | 本轮同输入、同环境、governor=performance |
| Linux V3 榜 B 固定参考 | 219.19（1 次） | 739.38（1 次） | 958.57（15 分 59 秒） | 同输入同环境；同样板 B 口径 |
| 旧 Linux V1（12/27） | 120.30 | 844.92（4 路） | 973.5 | 历史参照；同批输入，但为上一轮脚本/控制条件 |
| 旧 Linux V2（12/27） | 108.40（3×T4） | 925.29（4 路） | 1042.0 | 历史参照；同上 |
| 旧 Mac V1（M4，12/27） | 280 | 626 | 910 | **仅历史参照**：输入不是同一批文件、软件版本不同，禁止与本轮直接宣判胜负 |

- 榜 A 相对榜 B：847.20 vs 958.57，省 **111.38 s（−11.62%）**，加速 **1.13×**。
- 相对旧 Linux V1：−126.30 s（−12.97%）；相对旧 Linux V2：−194.80 s（−18.70%）。
- 烧录单阶段：739.68 s 相对旧 V1 844.92 s 降 **12.46%**，相对旧 V2 925.29 s 降 **20.06%**；**未达到方案里“烧录 <700 s”的目标**（差约 40 s）。
- 本表只含 ASR + 硬字幕烧录；不含抽音频、构建字幕、LLM 校对、下载、笔记等非基准阶段。

### 5.4 按有效核归一化（榜 B）

| 阶段/配置 | xRT | 有效核 | xRT / 有效核 |
|---|---:|---:|---:|
| ASR opt `3w×T4`（中位） | 148.31x | 18.18 | **8.16** |
| ASR ref `1w×T4` | 72.74x | 6.88 | **10.57** |
| 烧录 opt `1w×T10×stillimage×copy`（中位） | 21.56x | 7.24 | **2.98** |
| 烧录 ref `1w×auto×off×aac160` | 21.56x | 8.18 | **2.64** |

解读：ASR 多进程吞吐高但每核效率略低于单进程（8.16 vs 10.57），是用更多核换墙钟；烧录优化配置每核吞吐更高（2.98 vs 2.64），因为 `copy` 省去 AAC 编码的额外 CPU。

## 6. 验证与监控

### 6.1 输出校验

- **烧录**：`validation/` 与各轮 `validation.json`：4 轮 × 8 集 = 32 个输出全部 `ok=True`，H.264 + AAC，时长差 **0.0 s**；opt 三轮每集字节数一致（总 461,403,655 bytes），ref 每集与旧 V1 对照大小一致（总 601,777,487 bytes）。
- **ASR**：opt 两轮 + ref 一轮共 24 个单集输出，全部成功；总段数均 2379，文本签名均 `0df2a9f93172b176`；opt 两轮逐集文本完全一致。
- **脚本**：`scripts/benchmark-v3.py` 通过语法检查与全流程运行（pilot → full → report）。

### 6.2 抽 5 帧对比（p01）

- 时间点：300、800、1300、1800、2200 s；对比旧 V1 输出 `bench-out/p01/p01_硬字幕_v1.mp4` 与 V3 opt run1 `.../opt-w1t10-still-copy/run1/p01/out.mp4`（另存 ref run1 帧作对照）。
- 产物：`frame-check-p01.png`（上排旧 V1，下排 V3 opt；每格标注时间点）与 `frame-check/p01_{old,opt}_{300,800,1300,1800,2200}s.jpg`；ref 帧只用于人工核对，未入库。
- 目视结果：5 个时间点的课件画面、字幕位置/断句/文字一致；无缺字幕、无重影、无黑帧、无字幕截断；stillimage 只改变编码策略，不改变烧录内容或字体布局。
- 帧级 SSIM（提取帧 JPEG 后两两对比，仅作辅助，不等同全视频 SSIM）：300 s 0.9896、800 s 0.9898、1300 s 0.9933、1800 s 0.9938、2200 s 0.9947。

### 6.3 监控摘要（`monitor.csv`，清理后 4761 行）

| stage | 采样数 | 峰值 load1 | 最大 busy | 平均频率 (MHz) | 最高封装温 (℃) | 最高传感器温 (℃) | 最大风扇 (RPM) |
|---|---:|---:|---:|---:|---:|---:|---:|
| asr-full:opt-w3t4:r1 | 106 | 18.3 | 100.0% | 3635.8 | 83 | 84 | 4000 |
| asr-full:opt-w3t4:r2 | 106 | 20.6 | 100.0% | 3623.8 | 84 | 86 | 4000 |
| asr-full:ref-w1t4:r1 | 218 | 18.9 | 36.4% | 2368.5 | 74 | 74 | 4000 |
| burn-full:opt-w1t10-still-copy:r1 | 733 | 8.2 | 46.2% | 4162.1 | 74 | 74 | 3000 |
| burn-full:opt-w1t10-still-copy:r2 | 758 | 8.0 | 43.6% | 4179.3 | 76 | 76 | 3000 |
| burn-full:opt-w1t10-still-copy-r3:r1 | 732 | 12.1 | 39.3% | 4183.5 | 73 | 73 | 3500 |
| burn-full:ref-w1auto-off-aac160:r1 | 731 | 12.3 | 48.8% | 4257.6 | 82 | 82 | 3500 |

- 未观察到热降频：ASR 最高传感器温 86 ℃、封装 84 ℃，仍保持平均 3.62 GHz；烧录平均 4.16–4.18 GHz，最高 76 ℃。风扇峰值 4000 RPM（ASR）/3500 RPM（烧录）。
- 额外说明：ASR 的 load1 峰值 20.6 略高于 CPU 线程数，符合多进程 + Node/监控自身的短时叠加；烧录 load1 8–12，平均 busy 仅 38%，这是 x264 单路线程并行度上限的体现，不是系统空闲。

### 6.4 异常与处理记录

1. **opt 烧录 run2 的 p04 长尾**：126.016 s，比另两轮 100.76/100.82 s 慢约 25%；同一轮其余 7 集与 run1/run3 差 <0.5%；温度/频率正常。按计划补跑 run3（738.805 s）并取 3 次中位 739.681 s；未发现可复现的降频或热问题。
2. **monitor 冒烟残留**：首次冒烟 17 行与正式 pilot 同名，已剔除；不影响任何 CSV/报告数字。
3. **试点片段与完整输入音频差异**：`clip60/300` 音频为 128k，完整源为 85–90k；ABBA 只用于速度判断，体积结论取完整 8 集。
4. **环境恢复**：测试全部结束后（含抽帧）已将 20/20 CPU governor 恢复为 `powersave`；PL1/PL2 保持 110 W/168 W 未改。
5. **未执行项**：QSV/硬件编码对照、Mac V3 实测、完整端到端 LLM 校对/笔记计时均未在本轮进行。

## 7. 复现命令

### 7.1 Linux 本轮关键命令（CLI 示例，路径可按实际替换）

```sh
cd /home/cr72403/文档/默认项目/lecture-video-pipeline
V=/home/cr72403/文档/默认项目/videos/gaoshu-v1
A=/home/cr72403/文档/默认项目/bench-out
S=skill

# 环境固化
python3 scripts/benchmark-v3.py env --out bench-v3 --videos "$V" --ass-dir "$A" --skill-dir "$S"

# 校准（汇总到 bench-v3/linux/）
python3 scripts/benchmark-v3.py asr-pilot --out bench-v3 --videos "$V" --ass-dir "$A" --skill-dir "$S"
python3 scripts/benchmark-v3.py burn-pilot --out bench-v3 --videos "$V" --ass-dir "$A" \
  --workers 1,2,3,4 --threads auto,4,6,8,10 --tunes off,stillimage --audio copy \
  --clip-seconds 60 --repeats 1 --warmup 1 --label matrix
# 300s 复核 / 细扫 / ABBA 按 docs/V3-plan.md 参数追加 --label

# 完整 8 集：opt ×2、ref ×1
python3 scripts/benchmark-v3.py asr-full --out bench-v3 --videos "$V" --ass-dir "$A" \
  --workers 3 --threads 4 --repeats 2 --label opt-w3t4
python3 scripts/benchmark-v3.py asr-full --out bench-v3 --videos "$V" --ass-dir "$A" \
  --workers 1 --threads 4 --repeats 1 --label ref-w1t4
python3 scripts/benchmark-v3.py burn-full --out bench-v3 --videos "$V" --ass-dir "$A" \
  --workers 1 --threads 10 --tune stillimage --audio copy --repeats 2 --label opt-w1t10-still-copy
# opt 两轮差 >3%，补跑第 3 次
python3 scripts/benchmark-v3.py burn-full --out bench-v3 --videos "$V" --ass-dir "$A" \
  --workers 1 --threads 10 --tune stillimage --audio copy --repeats 1 --label opt-w1t10-still-copy-r3
python3 scripts/benchmark-v3.py burn-full --out bench-v3 --videos "$V" --ass-dir "$A" \
  --workers 1 --threads auto --tune off --audio aac160 --repeats 1 --label ref-w1auto-off-aac160

# 自动汇总
python3 scripts/benchmark-v3.py report --out bench-v3
```

注意：运行前将 governor 设为 `performance`、确认 AC 供电与 PL1/PL2 上限；结束后恢复 `powersave`。

### 7.2 Mac 侧交接（尚未执行）

Mac 侧用同一脚本、同一口径运行（M4 的最终参数以 Mac 本机 pilot 结果为准，不要照抄 Linux 的 `3×T4`）：

```sh
python3 scripts/benchmark-v3.py env  --out bench-v3 --videos <8集目录> --ass-dir <ASS目录> --skill-dir <skill目录>
python3 scripts/benchmark-v3.py asr-pilot  --out bench-v3 --videos <8集目录> --ass-dir <ASS目录> --skill-dir <skill目录>
python3 scripts/benchmark-v3.py burn-pilot --out bench-v3 --videos <8集目录> --ass-dir <ASS目录> \
  --workers 1,2,3,4 --threads auto,4,6,8,10 --tunes off,stillimage --audio copy \
  --clip-seconds 60 --repeats 1 --warmup 1 --label matrix
# 按 pilot 选出的配置执行 asr-full / burn-full（最优 ×2、榜 B ×1；差 >3% 补跑）
python3 scripts/benchmark-v3.py report --out bench-v3
```

交接注意：
1. 先比对 Mac `env.json` 的 `input_sha256` 与本目录 `env.json` 是否一致；不一致则报告标为“不同输入”，不混用旧 Mac 数字。
2. Mac 软件版本（ffmpeg 9.1、Node 26）与本轮 Linux（8.0.1、Node 22）不同，报告需保留版本行。
3. 只有 Mac V3 跑完后，才能给出 Mac V3 最优与 Linux V3 最优的正式双平台对照；本轮不代替 Mac 实测。

## 8. 交付物与已知局限

### 8.1 主要文件

- `bench-v3/linux/BENCH-V3-REPORT.md`：本报告
- `bench-v3/linux/report-auto.md`：脚本自动生成的数值汇总（pilot 全表、ASR/烧录完整表、监控全表）
- `bench-v3/linux/env.json`、`monitor.csv`（清理后 4761 行）、`commands.log`
- `bench-v3/linux/*.csv`：pilot、完整 ASR、完整烧录原始数据
- `bench-v3/linux/validation/`：完整轮 validation.json 副本（原始文件仍保留在各 run 目录）
- `bench-v3/linux/PILOT-FINDINGS.md`、`bench-v3/linux/FULL-RESULTS-NOTES.md`：校准与完整轮过程记录
- `bench-v3/linux/frame-check-p01.png`、`frame-check/`：5 帧对比
- `scripts/benchmark-v3.py`、`docs/V3-plan.md`、`docs/V3-optimization.md`、`README.md`

大体积运行产物（视频、缓存 WAV、试点 MP4、日志等，约 2.7 GB）保留在本机 `bench-v3/linux/`，通过 `.gitignore` 不进入 Git 分支。

### 8.2 已知局限

1. **无 Mac V3 数据**：不能给出同输入双平台最终胜负；任何把旧 Mac 910 s 与本轮 847.2 s 直接比较的说法都不成立。
2. **烧录未达 <700 s 目标**：CPU x264 在当前配置/输入下约 739.7 s 平台；如要突破需另测硬件编码（QSV）或改变编码参数，但均超出“未经质量验收不默认替换”的边界，本轮未做。
3. **p04 run2 长尾原因未定位**：只知是单集瞬时异常，非温度/降频；三次中位与参考均稳定在 739 s 左右。
4. **软件版本与 Mac 不同**：按实际记录，不强行同版。
5. **`stillimage` 质量只在 300 s 片段做 SSIM + p01 抽帧**：完整 8 集抽 5 帧目视通过，未对全部 8 集做逐帧质量指标（如 VMAF）。
6. **只测 CPU 路径**：SenseVoice CPU 推理、CPU x264；GPU/NPU/硬件编码不在本轮范围。
