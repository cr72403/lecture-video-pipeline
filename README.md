# Linux 满载性能基准数据（Ultra 7 255HX vs Apple M4）

测试日期：2026-12-27 23:18–23:51（UTC+8）  
机器：Lenovo Legion Y7000 IAX10（Intel Core Ultra 7 255HX，20 核 20 线程，14.5 GiB，Ubuntu 26.04.1，ffmpeg 8.0.1，Node v22.22.1）  
对照基线：Apple M4 10 核（4P+6E）/ 16 GB（见 `inputs/LINUX-BENCHMARK.md`）

## 先看结论

| 阶段 | Mac M4 基线 | Linux 满载结果 | 更快 |
|---|---:|---:|---|
| ASR V1 | 280 s / 56.9x | **120.30 s / 132.54x**（2×T7，18.71 有效核，CPU 95.9%） | **Linux，快 2.33 倍** |
| 硬字幕 V1 | 626 s / 25.5x | 844.92 s / 18.87x（4 路并发，17.36 有效核，CPU 90.5%） | **Mac，快 35%** |
| 等效本地总时间 V1 | 910 s | 973.5 s | **Mac，快 6.9%** |
| ASR V2 | 参考 84.6x（不同视频） | **108.40 s / 147.09x**（3×T4，18.21 有效核，CPU 92.3%） | Linux（比 V1 快约 11%） |
| 硬字幕 V2 | 参考 21.4x（不同视频） | 925.29 s / 17.23x（4 路并发，16.63 有效核） | — |
| 等效本地总时间 V2 | — | 1042.0 s | — |

- 整轮同时跑完 8 集 × V1/V2 两套流程：**2007.18 s（33 分 27 秒）**。
- 全程 CPU 平均忙碌 **90.9%**，最高温度 **86°C**，风扇最高 **4000 RPM**，平均频率 4201 MHz。
- 输出体积：V1 **573.91 MB**，V2 **450.15 MB**（V2 小 21.6%）。
- 16 个硬字幕成片均校验为 H.264 + AAC，时长与源一致；成片和音频（约 1.5 GB）未上传，仅上传测量数据、日志、字幕和脚本。

一句话：**ASR 是 Linux 赢；硬字幕烧录是 Mac 赢；整条本地流程 Mac 小幅领先。**

完整报告：[`bench-out/BENCHMARK-REPORT.md`](bench-out/BENCHMARK-REPORT.md)

## 数据目录

- `bench-out/BENCHMARK-REPORT.md`：完整基准报告（方法、试点、每集/每阶段表、对比解读、复现命令）
- `bench-out/benchmark-results.csv`：每集明细
- `bench-out/stages.csv`：各阶段汇总（墙钟、聚合 xRT、有效核、CPU 忙碌率、温度、风扇、频率）
- `bench-out/monitor.csv`：1 秒粒度监控（load、CPU、频率、温度、风扇）
- `bench-out/asr-pilot-summary.txt`：p08 的 12 组 ASR 调度试点数据
- `bench-out/env.txt`、`bench-out/env-extra.txt`：环境与满载方案说明
- `bench-out/run-summary.json`、`bench-out/full-run.log`：运行摘要和日志
- `bench-out/benchmark_full.py`、`bench-out/analyze_full.py`：满载编排与汇总脚本
- `bench-out/p01/` … `p08/`：每集的时间记录、ASR/字幕 JSON、srt/ass、转写文本与日志（不含 mp4/wav）
- `partial-sequential-3ep/`：官方串行脚本前 3 集的归档测量数据（未计入最终满载对比）
- `inputs/`：输入视频元数据（SHA256）与 Mac 基线指南原文

## 复现

```bash
python3 bench-out/benchmark_full.py \
  --videos videos/gaoshu-v1 --skill lecture-video-pipeline/skill --out bench-out \
  --v1-threads 7 --v1-workers 2 --v2-threads 4 --v2-workers 3 --burn-workers 4
```

测试前将 20 核 governor 设为 `performance`，测试结束后恢复 `powersave`；PL1=110 W / PL2=168 W 为固件允许的最大值，未额外限制。
