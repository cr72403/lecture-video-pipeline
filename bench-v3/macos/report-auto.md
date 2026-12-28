# V3 benchmark 自动汇总（原始数据）

- 平台: `macos`
- CPU: Apple M4 / 物理核 10 / 逻辑核 10 / 内存 16.0 GiB
- Node: v26.15.1 | ffmpeg: ffmpeg version 9.1-https://www.martin-riedl.de Copyright (c) 2000-2026 the FFmpeg developers | sherpa-onnx-node: 1.13.8
- 电源状态: `{"governors": {}, "epp": {}, "platform_profile": null, "power_supply_online": {}, "intel_pstate_no_turbo": null, "pkg_temp_control": null}`

## ASR pilot（asr-pilot.csv）

| mode | label | workers | threads | n | wall_s(median) | xRT(median) | effective_cores(median) | segments(median) |
|---|---|---|---|---|---|---|---|---|
| single | p08 | 1 | 4 | 2 | 20.48 | 69.73 | 4.29 | 210.00 |
| single | p08 | 1 | 6 | 2 | 21.66 | 65.94 | 5.94 | 210.00 |
| single | p08 | 1 | 8 | 2 | 21.20 | 67.35 | 7.47 | 210.00 |
| single | p08 | 1 | 10 | 2 | 22.65 | 63.05 | 8.73 | 210.00 |
| batch | p02+p06+p03+p08 | 2 | 4 | 1 | 81.73 | 87.34 | 8.16 | 1052.00 |
| batch | p02+p06+p03+p08 | 3 | 4 | 1 | 102.75 | 69.47 | 8.69 | 1052.00 |
| batch | p02+p06+p03+p08 | 4 | 4 | 1 | 121.59 | 58.71 | 9.46 | 1052.00 |

## Burn pilot abba-audio（burn-pilot-abba-audio.csv）

| audio | workers | threads | tune | n | wall_s(median) | xRT_aggregate(median) | effective_cores(median) | out_MB(median) |
|---|---|---|---|---|---|---|---|---|
| copy | 4 | 4 | stillimage | 2 | 38.74 | 30.98 | 9.55 | 9.60 |
| aac160 | 4 | 4 | stillimage | 2 | 40.01 | 29.99 | 9.57 | 10.66 |

## Burn pilot finalists300（burn-pilot-finalists300.csv）

| audio | workers | threads | tune | n | wall_s(median) | xRT_aggregate(median) | effective_cores(median) | out_MB(median) |
|---|---|---|---|---|---|---|---|---|
| copy | 1 | 4 | stillimage | 1 | 13.74 | 21.83 | 5.49 | 9.60 |
| copy | 1 | 8 | stillimage | 1 | 12.04 | 24.93 | 7.34 | 9.60 |
| copy | 1 | 10 | stillimage | 1 | 11.68 | 25.69 | 7.85 | 9.60 |
| copy | 2 | 4 | stillimage | 1 | 19.73 | 30.41 | 9.10 | 9.60 |
| copy | 2 | 8 | stillimage | 1 | 21.16 | 28.35 | 8.62 | 9.60 |
| copy | 2 | 10 | stillimage | 1 | 20.30 | 29.56 | 9.08 | 9.60 |
| copy | 3 | 4 | stillimage | 1 | 28.79 | 31.26 | 9.49 | 9.60 |
| copy | 3 | 8 | stillimage | 1 | 30.52 | 29.49 | 9.07 | 9.60 |
| copy | 3 | 10 | stillimage | 1 | 29.19 | 30.83 | 9.47 | 9.60 |
| copy | 4 | 4 | stillimage | 1 | 38.27 | 31.36 | 9.57 | 9.60 |
| copy | 4 | 8 | stillimage | 1 | 39.47 | 30.41 | 9.40 | 9.60 |
| copy | 4 | 10 | stillimage | 1 | 38.53 | 31.14 | 9.60 | 9.60 |

## Burn pilot matrix（burn-pilot-matrix.csv）

| audio | workers | threads | tune | n | wall_s(median) | xRT_aggregate(median) | effective_cores(median) | out_MB(median) |
|---|---|---|---|---|---|---|---|---|
| copy | 1 | auto | off | 1 | 2.39 | 25.12 | 8.01 | 2.03 |
| copy | 1 | auto | stillimage | 1 | 2.36 | 25.39 | 8.00 | 1.98 |
| copy | 1 | 4 | off | 1 | 2.92 | 20.54 | 5.25 | 2.03 |
| copy | 1 | 4 | stillimage | 1 | 2.94 | 20.43 | 5.26 | 1.98 |
| copy | 1 | 6 | off | 1 | 2.66 | 22.55 | 7.14 | 2.03 |
| copy | 1 | 6 | stillimage | 1 | 2.64 | 22.75 | 7.17 | 1.98 |
| copy | 1 | 8 | off | 1 | 2.52 | 23.79 | 7.28 | 2.03 |
| copy | 1 | 8 | stillimage | 1 | 2.54 | 23.66 | 7.24 | 1.98 |
| copy | 1 | 10 | off | 1 | 2.33 | 25.72 | 8.20 | 2.03 |
| copy | 1 | 10 | stillimage | 1 | 2.40 | 25.03 | 7.92 | 1.98 |
| copy | 2 | auto | off | 1 | 4.04 | 29.70 | 9.25 | 2.03 |
| copy | 2 | auto | stillimage | 1 | 4.06 | 29.53 | 9.16 | 1.98 |
| copy | 2 | 4 | off | 1 | 4.10 | 29.28 | 8.95 | 2.03 |
| copy | 2 | 4 | stillimage | 1 | 4.08 | 29.40 | 8.99 | 1.98 |
| copy | 2 | 6 | off | 1 | 4.29 | 27.99 | 8.58 | 2.03 |
| copy | 2 | 6 | stillimage | 1 | 4.25 | 28.22 | 8.68 | 1.98 |
| copy | 2 | 8 | off | 1 | 4.32 | 27.76 | 8.54 | 2.03 |
| copy | 2 | 8 | stillimage | 1 | 4.31 | 27.85 | 8.58 | 1.98 |
| copy | 2 | 10 | off | 1 | 4.11 | 29.20 | 8.99 | 2.03 |
| copy | 2 | 10 | stillimage | 1 | 4.20 | 28.56 | 8.82 | 1.98 |
| copy | 3 | auto | off | 1 | 5.89 | 30.58 | 9.47 | 2.03 |
| copy | 3 | auto | stillimage | 1 | 5.87 | 30.69 | 9.54 | 1.98 |
| copy | 3 | 4 | off | 1 | 5.84 | 30.81 | 9.39 | 2.03 |
| copy | 3 | 4 | stillimage | 1 | 5.84 | 30.82 | 9.36 | 1.98 |
| copy | 3 | 6 | off | 1 | 6.02 | 29.88 | 9.14 | 2.03 |
| copy | 3 | 6 | stillimage | 1 | 6.07 | 29.65 | 9.13 | 1.98 |
| copy | 3 | 8 | off | 1 | 6.18 | 29.11 | 8.97 | 2.03 |
| copy | 3 | 8 | stillimage | 1 | 6.11 | 29.48 | 9.09 | 1.98 |
| copy | 3 | 10 | off | 1 | 5.93 | 30.37 | 9.35 | 2.03 |
| copy | 3 | 10 | stillimage | 1 | 5.96 | 30.20 | 9.33 | 1.98 |
| copy | 4 | auto | off | 1 | 7.83 | 30.65 | 9.55 | 2.03 |
| copy | 4 | auto | stillimage | 1 | 7.82 | 30.71 | 9.57 | 1.98 |
| copy | 4 | 4 | off | 1 | 7.73 | 31.04 | 9.47 | 2.03 |
| copy | 4 | 4 | stillimage | 1 | 7.78 | 30.84 | 9.38 | 1.98 |
| copy | 4 | 6 | off | 1 | 7.79 | 30.80 | 9.42 | 2.03 |
| copy | 4 | 6 | stillimage | 1 | 7.82 | 30.69 | 9.45 | 1.98 |
| copy | 4 | 8 | off | 1 | 7.89 | 30.42 | 9.42 | 2.03 |
| copy | 4 | 8 | stillimage | 1 | 7.93 | 30.28 | 9.40 | 1.98 |
| copy | 4 | 10 | off | 1 | 7.80 | 30.78 | 9.50 | 2.03 |
| copy | 4 | 10 | stillimage | 1 | 7.82 | 30.71 | 9.50 | 1.98 |

## ASR full opt-w2t4（asr-full-opt-w2t4.csv）

| label | workers | threads | n | wall_s(median) | xRT(median) | effective_cores(median) | xRT_per_core(median) |
|---|---|---|---|---|---|---|---|
| opt-w2t4 | 2 | 4 | 2 | 190.91 | 83.54 | 8.14 | 10.26 |

## ASR full ref-w1t4（asr-full-ref-w1t4.csv）

| label | workers | threads | n | wall_s(median) | xRT(median) | effective_cores(median) | xRT_per_core(median) |
|---|---|---|---|---|---|---|---|
| ref-w1t4 | 1 | 4 | 1 | 239.79 | 66.49 | 4.37 | 15.22 |

## Burn full opt-w4t4-still-copy（burn-full-opt-w4t4-still-copy.csv）

| label | workers | threads | tune | audio | n | wall_s(median) | xRT(median) | effective_cores(median) | xRT_per_core(median) | out_total_mb(median) |
|---|---|---|---|---|---|---|---|---|---|---|
| opt-w4t4-still-copy | 4 | 4 | stillimage | copy | 2 | 539.70 | 29.55 | 9.46 | 3.12 | 443.74 |

## Burn full ref-w1auto-off-aac160（burn-full-ref-w1auto-off-aac160.csv）

| label | workers | threads | tune | audio | n | wall_s(median) | xRT(median) | effective_cores(median) | xRT_per_core(median) | out_total_mb(median) |
|---|---|---|---|---|---|---|---|---|---|---|
| ref-w1auto-off-aac160 | 1 | auto | off | aac160 | 1 | 669.22 | 23.83 | 8.54 | 2.79 | 575.98 |

## 监控峰值（monitor.csv）

| stage | samples | peak_load1 | max_busy% | avg_freq | max_pkg_temp | max_temp | max_fan |
|---|---|---|---|---|---|---|---|
| asr-pilot:single:p08:T4:r1 | 21 | 4.4 |  |  |  |  |  |
| asr-pilot:single:p08:T6:r1 | 22 | 6.6 |  |  |  |  |  |
| asr-pilot:single:p08:T8:r1 | 21 | 7.9 |  |  |  |  |  |
| asr-pilot:single:p08:T10:r1 | 23 | 12.9 |  |  |  |  |  |
| asr-pilot:single:p08:T4:r2 | 21 | 12.9 |  |  |  |  |  |
| asr-pilot:single:p08:T6:r2 | 22 | 11.1 |  |  |  |  |  |
| asr-pilot:single:p08:T8:r2 | 22 | 11.4 |  |  |  |  |  |
| asr-pilot:single:p08:T10:r2 | 23 | 12.2 |  |  |  |  |  |
| asr-pilot:batch:2w4e:T4:r1 | 82 | 12.8 |  |  |  |  |  |
| asr-pilot:batch:3w4e:T4:r1 | 103 | 17.8 |  |  |  |  |  |
| asr-pilot:batch:4w4e:T4:r1 | 121 | 26.1 |  |  |  |  |  |
| burn-pilot:matrix:1w:autot:off:copy:r1 | 3 | 21.6 |  |  |  |  |  |
| burn-pilot:matrix:1w:autot:stillimage:copy:r1 | 3 | 21.6 |  |  |  |  |  |
| burn-pilot:matrix:1w:4t:off:copy:r1 | 3 | 21.6 |  |  |  |  |  |
| burn-pilot:matrix:1w:4t:stillimage:copy:r1 | 3 | 20.5 |  |  |  |  |  |
| burn-pilot:matrix:1w:6t:off:copy:r1 | 3 | 19.1 |  |  |  |  |  |
| burn-pilot:matrix:1w:6t:stillimage:copy:r1 | 3 | 19.1 |  |  |  |  |  |
| burn-pilot:matrix:1w:8t:off:copy:r1 | 3 | 18.4 |  |  |  |  |  |
| burn-pilot:matrix:1w:8t:stillimage:copy:r1 | 3 | 18.4 |  |  |  |  |  |
| burn-pilot:matrix:1w:10t:off:copy:r1 | 3 | 17.7 |  |  |  |  |  |
| burn-pilot:matrix:1w:10t:stillimage:copy:r1 | 3 | 17.7 |  |  |  |  |  |
| burn-pilot:matrix:2w:autot:off:copy:r1 | 5 | 18.4 |  |  |  |  |  |
| burn-pilot:matrix:2w:autot:stillimage:copy:r1 | 5 | 18.4 |  |  |  |  |  |
| burn-pilot:matrix:2w:4t:off:copy:r1 | 5 | 18.4 |  |  |  |  |  |
| burn-pilot:matrix:2w:4t:stillimage:copy:r1 | 5 | 18.3 |  |  |  |  |  |
| burn-pilot:matrix:2w:6t:off:copy:r1 | 5 | 18.1 |  |  |  |  |  |
| burn-pilot:matrix:2w:6t:stillimage:copy:r1 | 5 | 18.0 |  |  |  |  |  |
| burn-pilot:matrix:2w:8t:off:copy:r1 | 5 | 18.8 |  |  |  |  |  |
| burn-pilot:matrix:2w:8t:stillimage:copy:r1 | 5 | 18.8 |  |  |  |  |  |
| burn-pilot:matrix:2w:10t:off:copy:r1 | 5 | 19.8 |  |  |  |  |  |
| burn-pilot:matrix:2w:10t:stillimage:copy:r1 | 5 | 20.8 |  |  |  |  |  |
| burn-pilot:matrix:3w:autot:off:copy:r1 | 6 | 22.4 |  |  |  |  |  |
| burn-pilot:matrix:3w:autot:stillimage:copy:r1 | 6 | 24.6 |  |  |  |  |  |
| burn-pilot:matrix:3w:4t:off:copy:r1 | 6 | 24.1 |  |  |  |  |  |
| burn-pilot:matrix:3w:4t:stillimage:copy:r1 | 6 | 23.9 |  |  |  |  |  |
| burn-pilot:matrix:3w:6t:off:copy:r1 | 6 | 23.7 |  |  |  |  |  |
| burn-pilot:matrix:3w:6t:stillimage:copy:r1 | 7 | 23.7 |  |  |  |  |  |
| burn-pilot:matrix:3w:8t:off:copy:r1 | 7 | 24.1 |  |  |  |  |  |
| burn-pilot:matrix:3w:8t:stillimage:copy:r1 | 7 | 24.7 |  |  |  |  |  |
| burn-pilot:matrix:3w:10t:off:copy:r1 | 6 | 24.7 |  |  |  |  |  |
| burn-pilot:matrix:3w:10t:stillimage:copy:r1 | 6 | 24.8 |  |  |  |  |  |
| burn-pilot:matrix:4w:autot:off:copy:r1 | 8 | 29.3 |  |  |  |  |  |
| burn-pilot:matrix:4w:autot:stillimage:copy:r1 | 8 | 30.5 |  |  |  |  |  |
| burn-pilot:matrix:4w:4t:off:copy:r1 | 8 | 31.6 |  |  |  |  |  |
| burn-pilot:matrix:4w:4t:stillimage:copy:r1 | 8 | 30.8 |  |  |  |  |  |
| burn-pilot:matrix:4w:6t:off:copy:r1 | 8 | 30.9 |  |  |  |  |  |
| burn-pilot:matrix:4w:6t:stillimage:copy:r1 | 8 | 30.7 |  |  |  |  |  |
| burn-pilot:matrix:4w:8t:off:copy:r1 | 8 | 30.7 |  |  |  |  |  |
| burn-pilot:matrix:4w:8t:stillimage:copy:r1 | 8 | 31.1 |  |  |  |  |  |
| burn-pilot:matrix:4w:10t:off:copy:r1 | 8 | 31.4 |  |  |  |  |  |
| burn-pilot:matrix:4w:10t:stillimage:copy:r1 | 8 | 32.0 |  |  |  |  |  |
| burn-pilot:finalists300:1w:4t:stillimage:copy:r1 | 14 | 14.8 |  |  |  |  |  |
| burn-pilot:finalists300:1w:8t:stillimage:copy:r1 | 12 | 13.4 |  |  |  |  |  |
| burn-pilot:finalists300:1w:10t:stillimage:copy:r1 | 12 | 15.0 |  |  |  |  |  |
| burn-pilot:finalists300:2w:4t:stillimage:copy:r1 | 20 | 15.3 |  |  |  |  |  |
| burn-pilot:finalists300:2w:8t:stillimage:copy:r1 | 22 | 16.2 |  |  |  |  |  |
| burn-pilot:finalists300:2w:10t:stillimage:copy:r1 | 21 | 18.3 |  |  |  |  |  |
| burn-pilot:finalists300:3w:4t:stillimage:copy:r1 | 29 | 20.0 |  |  |  |  |  |
| burn-pilot:finalists300:3w:8t:stillimage:copy:r1 | 31 | 21.1 |  |  |  |  |  |
| burn-pilot:finalists300:3w:10t:stillimage:copy:r1 | 30 | 21.7 |  |  |  |  |  |
| burn-pilot:finalists300:4w:4t:stillimage:copy:r1 | 39 | 23.8 |  |  |  |  |  |
| burn-pilot:finalists300:4w:8t:stillimage:copy:r1 | 40 | 25.4 |  |  |  |  |  |
| burn-pilot:finalists300:4w:10t:stillimage:copy:r1 | 39 | 32.8 |  |  |  |  |  |
| burn-pilot:abba-audio:4w:4t:stillimage:copy:r1 | 39 | 30.9 |  |  |  |  |  |
| burn-pilot:abba-audio:4w:4t:stillimage:aac160:r1 | 40 | 29.5 |  |  |  |  |  |
| burn-pilot:abba-audio:4w:4t:stillimage:copy:r2 | 39 | 28.2 |  |  |  |  |  |
| burn-pilot:abba-audio:4w:4t:stillimage:aac160:r2 | 40 | 28.2 |  |  |  |  |  |
| asr-full:opt-w2t4:r1 | 188 | 13.8 |  |  |  |  |  |
| asr-full:opt-w2t4:r2 | 193 | 13.2 |  |  |  |  |  |
| asr-full:ref-w1t4:r1 | 239 | 13.6 |  |  |  |  |  |
| burn-full:opt-w4t4-still-copy:r1 | 530 | 27.7 |  |  |  |  |  |
| burn-full:opt-w4t4-still-copy:r2 | 543 | 30.2 |  |  |  |  |  |
| burn-full:ref-w1auto-off-aac160:r1 | 666 | 24.4 |  |  |  |  |  |

