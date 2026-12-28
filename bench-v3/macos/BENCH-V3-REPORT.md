# V3 macOS 实测报告（Apple M4）

- 日期：2026-12-28
- 机器：MacBook Air（Apple M4，10 核：4 性能核 + 6 能效核）/ 16 GB / macOS arm64
- 脚本：`scripts/benchmark-v3.py`（与 Linux V3 分支同一份，纯 Python 标准库）
- 原始数据：`report-auto.md`、`*.csv`、`env.json`、`monitor.csv`、`validation/`、`frame-check/`、`ssim-300-360.txt`
- 原始产物目录：`bench-v3/macos/`（完整视频不入 Git）

## 1. 结论摘要

| 项目 | 实测结果 | 固定参考（榜 B） | 结论 |
|---|---|---|---|
| ASR（8 集） | `workers=2 × threads=4`，2 轮：壁钟 188.25 / 193.56 s，中位 **190.91 s（83.54x，8.14 有效核，每核 10.26）** | `1 worker × T=4`：239.79 s（66.49x，4.37 有效核，每核 15.22） | 快 **1.26×**（省 48.9 s，−20.4%）；两轮文本签名完全一致（`segments=2379`，`15284859f2b340be`） |
| 硬字幕烧录（8 集） | `workers=4 × threads=4 × tune=stillimage × audio=copy`，2 轮：532.94 / 546.47 s，中位 **539.70 s（29.55x，9.46 有效核，每核 3.12）** | `1 worker × auto × off × aac160`：669.22 s（23.83x，8.54 有效核，每核 2.79） | 快 **1.24×**（省 129.5 s，−19.4%）；输出 **443.74 MB vs 575.98 MB（−23.0%）** |
| 本地合计（ASR+烧录） | 190.91 + 539.70 = **730.61 s（12 分 11 秒）** | 239.79 + 669.22 = **909.01 s（15 分 09 秒）** | 省 **178.40 s（−19.6%）** |
| 旧 Mac V1 基线（2026-12-27） | 旧 V1 本地合计 910 s（ASR T10 280 s + 烧录 626 s） | — | 新 V3 最优 **730.6 s**，比旧 V1 快 **19.7%**；本地总时间对得上（旧 910 s） |

**关键发现（与 Linux 相反的两点）**

1. **ASR**：Mac 最优仍是“少线程、多进程”，`2×T4`（87.3x 批量试点）优于 `3×T4`（69.5x）与 `4×T4`（58.7x）；单进程 T4 也是最快（约 70x），T6/T8/T10 反而更慢。M4 只有 4 个性能核，2 个 T4 进程已经贴近有效核上限（8.14 有效核）。
2. **烧录**：Linux 上“单路 `-threads 10`”最优（21.56x），但 Mac 上 **4 路并发 × 每路 `-threads 4`** 聚合最高（**31.36x**），明显高于单路（25.69x）。M4 的 4 个性能核适合 4 个 4 线程 ffmpeg 并行；60s 矩阵与 300s 复核结论一致。
3. `-tune stillimage` + `-c:a copy` 在 Mac 上同样是低风险收益：300s 片段 `stillimage` 输出约 9.595 MB，完整 8 集比参考口径小 23.0%；`copy` 相对 `aac160` 在 300s ABBA 中更快（38.74 vs 40.01 s）且片段小约 10%。
4. **所有完整烧录输出验证通过**：opt 2 轮 + ref 1 轮 × 8 集 = 24 个文件全部 H.264 + AAC、时长差 0.0 s；三轮输出总字节 opt 均为 443.74 MB（每轮逐集一致），ref 为 575.98 MB。

## 2. 环境与输入

| 项 | 值 |
|---|---|
| 系统 / CPU | macOS arm64；Apple M4（10 核：4P+6E） |
| 内存 | 16 GB |
| Node / ffmpeg | Node v26.15.1 / ffmpeg 9.1（martin-riedl 静态构建） |
| sherpa-onnx-node | 1.13.8（SenseVoice int8 + Silero VAD，模型 SHA256 校验 OK） |
| 电源 / 热状态 | AC Power（充电中）；`pmset -g therm` 无 thermal/performance warning |
| 输入 | 8 集高数上视频，总时长 15944.638 s（p01 2312.967 / p02 2114.181 / p03 1718.976 / p04 2177.037 / p05 2160.180 / p06 1877.267 / p07 2156.186 / p08 1427.844） |

**与 Linux V3 的输入差异（按 V3-plan 标注为“不同输入”）**

- 8 集时长逐集完全一致，但 Mac 文件 SHA256 与 Linux `env.json` 不同（重新下载/封装造成的二进制差异）：Mac 为 `p01 4d675429869e5c02`、`p02 3219dfc966479b4b`、`p03 e2f5832a7e104df4`、`p04 93cf5325e2734a26`、`p05 712580edbe3eedf6`、`p06 ce9a1a0b12bc4f75`、`p07 8c71f71ac990cd17`、`p08 baab9dd6c66f3b07`；Linux 为 `f0777f772f883464` 等。
- ASS 也不同：Mac 使用本机 8 集校对版 ASS（p01 `7a31431b…`、p08 `91308383…`），Linux 使用其 `bench-out` 下另一套 ASS。
- 因此：**Mac V1→V3 内部对比**使用同一批 Mac 输入与 ASS，有效；**Mac V3 vs Linux V3** 属于“内容/时长相同、二进制与软件版本不同”的跨平台参考对比，不能宣称严格控制变量。Mac 软件为 ffmpeg 9.1 / Node 26，Linux 为 ffmpeg 8.0.1 / Node 22。

## 3. 校准阶段（Pilot）

### 3.1 ASR 单进程 p08（1427.844 s，每档 2 次）

| 配置 | 两次壁钟 (s) | xRT 范围 | 有效核 |
|---|---:|---:|---:|
| 1w × T4 | 20.34 / 20.62 | 69.3–70.2x | 4.25–4.33 |
| 1w × T6 | 21.29 / 22.03 | 64.8–67.1x | 5.90–5.98 |
| 1w × T8 | 21.02 / 21.38 | 66.8–67.9x | 7.47–7.48 |
| 1w × T10 | 22.43 / 22.86 | 62.5–63.7x | 8.70–8.77 |

全部 8 次输出 `segments=210`、`text_sha=b5fa3c9cfdf7b8c0` 一致。

### 3.2 ASR 批量 4 短集（p08+p03+p06+p02，7138.268 s，LPT，T=4）

| workers | 壁钟 (s) | 聚合 xRT | 有效核 |
|---:|---:|---:|---:|
| 2 | **81.73** | **87.34x** | 8.16 |
| 3 | 102.75 | 69.47x | 8.69 |
| 4 | 121.59 | 58.71x | 8.95 |
| — | — | — | — |

三批文本 `text_sha=a03b1ba2f1b46130` 一致。选定：**ASR 最优 `w2×T4`**；榜 B 参考 `w1×T4`。

### 3.3 烧录 60 s 矩阵（40 组，clip60，audio=copy）

按 workers 汇总 xRT：w1 平均 23.50 / 最高 25.72；w2 平均 28.75 / 最高 29.70；w3 平均 30.16 / 最高 30.82；w4 平均 **30.69 / 最高 31.04**。最高组合：`w4_t4_off` 7.73 s（31.04x）、`w4_t4_stillimage` 7.78 s（30.84x）、`w3_t4_stillimage` 5.84 s（30.82x）。

### 3.4 烧录 300 s 复核（12 组，stillimage+copy）

| 配置 | 壁钟 (s) | xRT | 有效核 |
|---|---:|---:|---:|
| 1w×T4 | 13.74 | 21.83x | 5.49 |
| 1w×T8 | 12.04 | 24.93x | 7.34 |
| 1w×T10 | 11.68 | 25.69x | 7.85 |
| 2w×T4 | 19.73 | 30.41x | 9.10 |
| 2w×T8 | 21.16 | 28.35x | 8.62 |
| 2w×T10 | 20.30 | 29.56x | 9.08 |
| 3w×T4 | 28.79 | 31.26x | 9.49 |
| 3w×T8 | 30.52 | 29.49x | 9.07 |
| 3w×T10 | 29.19 | 30.83x | 9.47 |
| **4w×T4** | **38.27** | **31.36x** | **9.57** |
| 4w×T8 | 39.47 | 30.41x | 9.40 |
| 4w×T10 | 38.53 | 31.14x | 9.60 |

选定 **`workers=4, threads=4, tune=stillimage, audio=copy`**（w3×T4 仅差 0.3%，但 w4×T4 最高，且 8 集是 4+4 两波）。

### 3.5 音频 ABBA（w4×T4, stillimage, 300 s，clip）

| 音频策略 | 两次壁钟 (s) | xRT | 输出 (MB) |
|---|---|---:|---:|
| copy | 38.71 / 38.77 | 31.0 / 30.9 | 9.595 |
| aac160 | 39.93 / 40.09 | 30.1 / 29.9 | 10.656 |

`copy` 更快（约 −3% 时间）且片段体积小约 10%。选择 `copy`。

## 4. 完整 8 集结果

### 4.1 ASR 完整 8 集

| 配置 | run | 壁钟 (s) | xRT | 有效核 | 每有效核 xRT | CPU 时间 (s) | maxrss (KB) | 文本签名 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| opt `2w×T4` | 1 | 188.253 | 84.70 | 8.13 | 10.418 | 1530.40 | 1,328,496 | `15284859f2b340be` |
| opt `2w×T4` | 2 | 193.560 | 82.38 | 8.16 | 10.095 | 1579.30 | 1,344,416 | 同上 |
| **opt 中位** | — | **190.91** | **83.54** | **8.14** | **10.26** | — | — | 一致 |
| ref `1w×T4` | 1 | 239.794 | 66.49 | 4.37 | 15.216 | 1048.47 | 1,294,336 | 同上 |

两轮 opt 与 ref 的 8 集文本签名完全一致（`validation.consistency.r2_vs_r1.same=true`、`diff_episodes=[]`），全部 `ok=True`、`segments=2379`；两轮差 2.82%（<3%，无需补跑）。

### 4.2 硬字幕烧录完整 8 集

| 配置 | run | 壁钟 (s) | xRT | 有效核 | 每有效核 xRT | 输出 (MB) | 时长差 (s) | valid |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| opt `4w×T4×stillimage×copy` | 1 | 532.935 | 29.92 | 9.47 | 3.159 | 443.74 | 0.0 | True |
| opt 同上 | 2 | 546.474 | 29.18 | 9.45 | 3.088 | 443.74 | 0.0 | True |
| **opt 中位** | — | **539.70** | **29.55** | **9.46** | **3.12** | **443.74** | 0.0 | True |
| ref `1w×auto×off×aac160` | 1 | 669.216 | 23.83 | 8.54 | 2.79 | 575.98 | 0.0 | True |

- 三轮（opt r1/r2 + ref r1）× 8 集全部 H.264 + AAC、`duration_diff_s=0.0`；opt 两轮每集字节数一致，总 443.74 MB。
- opt 相对 ref 省 129.51 s（−19.4%），输出少 132.24 MB（−23.0%）。两轮差 2.54%（<3%，无需补跑）。

### 4.3 本地总时间

| 口径 | ASR (s) | 烧录 (s) | 合计 (s) |
|---|---:|---:|---:|
| **Mac V3 最优（榜 A）** | 190.91（2 轮中位） | 539.70（2 轮中位） | **730.61（12 分 11 秒）** |
| Mac V3 固定参考（榜 B） | 239.79 | 669.22 | 909.01（15 分 09 秒） |
| 旧 Mac V1（2026-12-27） | 280 | 626 | 910（历史） |

榜 A 相对榜 B 省 178.40 s（−19.6%）；相对旧 Mac V1 省约 179.4 s（−19.7%）。旧 Mac V1 的 ASR 是 `T=10`，比本轮固定参考 `T=4` 慢 40 s，而烧录旧记录 626 s 比本轮固定参考 669 s 快 43 s，总时间接近 910 s 属于两项抵消；跨日期条件不同，旧 V1 只作历史参照。

## 5. 验证、质量与监控

- **完整输出验证**：24 个完整烧录输出全部 `ok=True`、`vcodec=h264`、`acodec=aac`、`duration_diff_s=0.0`；ASR 24 个单集输出全部 `ok=True`、`segments=2379`。
- **抽帧**：p01 在 300/800/1300/1800/2200 s 各抽 opt/ref 帧 10 张到 `frame-check/`；时长与字幕位置正常（完整视频人工目视检查未做逐帧）。
- **SSIM**：p01 300–360 s（1800 帧）opt vs ref，逐帧 SSIM All 约 **0.99906**、Y 约 **0.99916**（日志 `ssim-300-360.txt`）；说明 `stillimage` 对画面质量影响很小。
- **监控限制**：`monitor.csv` 在 macOS 上只记录到 load1/5/15，CPU busy/频率/温度/风扇列为空（脚本 macOS 采集路径未实现，报告不伪造这些指标）；热状态由 `pmset -g therm` 无 warning 补充。完整阶段 load1 均值/峰值：ASR opt 13.02/13.81、11.87/13.17，ASR ref 9.00/13.64；烧录 opt 23.03/27.74、26.32/30.16，烧录 ref 17.62/24.43。

## 6. 复现命令（Mac）

```sh
cd <repo>/mac-v3-work   # 或任意目录，需具备 scripts/benchmark-v3.py、videos/、ass/、skill/
export PATH="$HOME/.local/bin:$PATH"
# 1) 环境固化
python3 scripts/benchmark-v3.py env --out bench-v3 --videos videos --ass-dir ass --skill-dir "$HOME/.config/opencode/skills/lecture-video-subtitles"
# 2) Pilot
python3 scripts/benchmark-v3.py asr-pilot --out bench-v3 --videos videos --ass-dir ass --skill-dir "$HOME/.config/opencode/skills/lecture-video-subtitles"
python3 scripts/benchmark-v3.py burn-pilot --out bench-v3 --videos videos --ass-dir ass --skill-dir "$HOME/.config/opencode/skills/lecture-video-subtitles" \
  --workers 1,2,3,4 --threads auto,4,6,8,10 --tunes off,stillimage --audio copy --clip-seconds 60 --repeats 1 --warmup 1 --label matrix
python3 scripts/benchmark-v3.py burn-pilot --out bench-v3 --videos videos --ass-dir ass --skill-dir "$HOME/.config/opencode/skills/lecture-video-subtitles" \
  --workers 1,2,3,4 --threads 4,8,10 --tunes stillimage --audio copy --clip-seconds 300 --repeats 1 --warmup 1 --label finalists300
python3 scripts/benchmark-v3.py burn-pilot --out bench-v3 --videos videos --ass-dir ass --skill-dir "$HOME/.config/opencode/skills/lecture-video-subtitles" \
  --workers 4 --threads 4 --tunes stillimage --audio copy,aac160 --clip-seconds 300 --repeats 2 --warmup 1 --label abba-audio
# 3) 完整 8 集
python3 scripts/benchmark-v3.py asr-full --out bench-v3 --videos videos --ass-dir ass --skill-dir "$HOME/.config/opencode/skills/lecture-video-subtitles" --workers 2 --threads 4 --repeats 2 --label opt-w2t4
python3 scripts/benchmark-v3.py asr-full --out bench-v3 --videos videos --ass-dir ass --skill-dir "$HOME/.config/opencode/skills/lecture-video-subtitles" --workers 1 --threads 4 --repeats 1 --label ref-w1t4
python3 scripts/benchmark-v3.py burn-full --out bench-v3 --videos videos --ass-dir ass --skill-dir "$HOME/.config/opencode/skills/lecture-video-subtitles" --workers 4 --threads 4 --tune stillimage --audio copy --repeats 2 --label opt-w4t4-still-copy
python3 scripts/benchmark-v3.py burn-full --out bench-v3 --videos videos --ass-dir ass --skill-dir "$HOME/.config/opencode/skills/lecture-video-subtitles" --workers 1 --threads auto --tune off --audio aac160 --repeats 1 --label ref-w1auto-off-aac160
python3 scripts/benchmark-v3.py report --out bench-v3
```

运行期间保持 AC 电源、无其他重负载；建议 `caffeinate -dimsu` 防止休眠。

## 7. 已知限制

1. **与 Linux 不同输入/不同软件版本**：Mac 8 集视频 SHA256 与 Linux `env.json` 不同、ASS 不同；Mac 用 ffmpeg 9.1/Node 26，Linux 用 8.0.1/Node 22。跨平台对比仅作参考，不能宣称严格变量控制。
2. **监控字段不全**：macOS 无 CPU busy/频率/温度/风扇数据；热限制仅靠 `pmset -g therm` 无告警确认。
3. **完整输出只做自动验证 + p01 抽帧/60s SSIM**：未对全部 8 集做 VMAF/全片 SSIM；`frame-check` 抽帧已生成，未逐帧人工检查。
4. **旧 Mac V1 是历史记录**（旧流程、ASR T10 单进程），对照条件与本次不同。
5. **无 QSV/VideoToolbox 对照**：本轮仍只测 CPU x264 路径。
