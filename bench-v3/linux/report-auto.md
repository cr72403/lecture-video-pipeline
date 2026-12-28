# V3 benchmark 自动汇总（原始数据）

- 平台: `linux`
- CPU: Intel(R) Core(TM) Ultra 7 255HX / 物理核 20 / 逻辑核 20 / 内存 14.55 GiB
- Node: v22.22.1 | ffmpeg: ffmpeg version 8.0.1-3ubuntu2 Copyright (c) 2000-2025 the FFmpeg developers | sherpa-onnx-node: 1.13.8
- 电源状态: `{"governors": {"performance": 20}, "epp": {"default": 20}, "platform_profile": "custom", "power_supply_online": {"ADP0": "1", "ucsi-source-psy-USBC000:001": "0", "ucsi-source-psy-USBC000:002": "0"}, "intel_pstate_no_turbo": "0", "pkg_temp_control": "INT3400 Thermal"}`

## ASR pilot（asr-pilot.csv）

| mode | label | workers | threads | n | wall_s(median) | xRT(median) | effective_cores(median) | segments(median) |
|---|---|---|---|---|---|---|---|---|
| single | p08 | 1 | 4 | 2 | 19.74 | 72.34 | 6.84 | 210.00 |
| single | p08 | 1 | 6 | 2 | 18.15 | 78.65 | 8.76 | 210.00 |
| single | p08 | 1 | 8 | 2 | 16.69 | 85.55 | 10.66 | 210.00 |
| single | p08 | 1 | 10 | 2 | 17.41 | 82.00 | 12.59 | 210.00 |
| batch | p02+p06+p03+p08 | 2 | 4 | 1 | 55.60 | 128.38 | 13.44 | 1052.00 |
| batch | p02+p06+p03+p08 | 3 | 4 | 1 | 54.92 | 129.98 | 15.65 | 1052.00 |
| batch | p02+p06+p03+p08 | 4 | 4 | 1 | 61.68 | 115.74 | 18.38 | 1052.00 |

## Burn pilot abba_aac1（burn-pilot-abba_aac1.csv）

| audio | workers | threads | tune | n | wall_s(median) | xRT_aggregate(median) | effective_cores(median) | out_MB(median) |
|---|---|---|---|---|---|---|---|---|
| aac160 | 1 | 10 | off | 1 | 14.47 | 20.73 | 7.56 | 10.72 |

## Burn pilot abba_aac2（burn-pilot-abba_aac2.csv）

| audio | workers | threads | tune | n | wall_s(median) | xRT_aggregate(median) | effective_cores(median) | out_MB(median) |
|---|---|---|---|---|---|---|---|---|
| aac160 | 1 | 10 | off | 1 | 13.97 | 21.47 | 7.64 | 10.72 |

## Burn pilot abba_copy1（burn-pilot-abba_copy1.csv）

| audio | workers | threads | tune | n | wall_s(median) | xRT_aggregate(median) | effective_cores(median) | out_MB(median) |
|---|---|---|---|---|---|---|---|---|
| copy | 1 | 10 | off | 1 | 14.36 | 20.89 | 6.96 | 9.81 |

## Burn pilot abba_copy2（burn-pilot-abba_copy2.csv）

| audio | workers | threads | tune | n | wall_s(median) | xRT_aggregate(median) | effective_cores(median) | out_MB(median) |
|---|---|---|---|---|---|---|---|---|
| copy | 1 | 10 | off | 1 | 13.84 | 21.67 | 7.03 | 9.81 |

## Burn pilot finalists300（burn-pilot-finalists300.csv）

| audio | workers | threads | tune | n | wall_s(median) | xRT_aggregate(median) | effective_cores(median) | out_MB(median) |
|---|---|---|---|---|---|---|---|---|
| copy | 1 | 4 | off | 1 | 16.40 | 18.30 | 4.54 | 9.81 |
| copy | 1 | 8 | off | 1 | 14.00 | 21.43 | 6.63 | 9.81 |
| copy | 1 | 10 | off | 1 | 13.87 | 21.63 | 7.04 | 9.81 |
| copy | 2 | 4 | off | 1 | 28.67 | 20.92 | 10.55 | 9.81 |
| copy | 2 | 8 | off | 1 | 29.17 | 20.57 | 11.63 | 9.81 |
| copy | 2 | 10 | off | 1 | 29.12 | 20.61 | 11.83 | 9.81 |
| copy | 3 | 4 | off | 1 | 45.30 | 19.87 | 15.13 | 9.81 |
| copy | 3 | 8 | off | 1 | 45.80 | 19.65 | 15.35 | 9.81 |
| copy | 3 | 10 | off | 1 | 45.93 | 19.59 | 15.60 | 9.81 |
| copy | 4 | 4 | off | 1 | 61.98 | 19.36 | 16.35 | 9.81 |
| copy | 4 | 8 | off | 1 | 62.72 | 19.13 | 16.69 | 9.81 |
| copy | 4 | 10 | off | 1 | 62.77 | 19.12 | 16.71 | 9.81 |

## Burn pilot matrix（burn-pilot-matrix.csv）

| audio | workers | threads | tune | n | wall_s(median) | xRT_aggregate(median) | effective_cores(median) | out_MB(median) |
|---|---|---|---|---|---|---|---|---|
| copy | 1 | auto | off | 1 | 3.03 | 19.78 | 6.96 | 2.03 |
| copy | 1 | auto | stillimage | 1 | 2.93 | 20.46 | 7.10 | 1.98 |
| copy | 1 | 4 | off | 1 | 3.44 | 17.45 | 4.51 | 2.03 |
| copy | 1 | 4 | stillimage | 1 | 3.33 | 17.99 | 4.83 | 1.98 |
| copy | 1 | 6 | off | 1 | 2.88 | 20.80 | 6.33 | 2.03 |
| copy | 1 | 6 | stillimage | 1 | 2.87 | 20.88 | 6.35 | 1.98 |
| copy | 1 | 8 | off | 1 | 2.89 | 20.74 | 6.43 | 2.04 |
| copy | 1 | 8 | stillimage | 1 | 2.88 | 20.82 | 6.46 | 1.98 |
| copy | 1 | 10 | off | 1 | 2.85 | 21.05 | 6.87 | 2.03 |
| copy | 1 | 10 | stillimage | 1 | 2.86 | 21.01 | 6.84 | 1.98 |
| copy | 2 | auto | off | 1 | 5.99 | 20.02 | 11.50 | 2.03 |
| copy | 2 | auto | stillimage | 1 | 5.92 | 20.29 | 11.52 | 1.98 |
| copy | 2 | 4 | off | 1 | 5.83 | 20.59 | 10.37 | 2.03 |
| copy | 2 | 4 | stillimage | 1 | 5.83 | 20.59 | 10.40 | 1.98 |
| copy | 2 | 6 | off | 1 | 5.91 | 20.31 | 11.37 | 2.03 |
| copy | 2 | 6 | stillimage | 1 | 5.90 | 20.33 | 11.38 | 1.98 |
| copy | 2 | 8 | off | 1 | 5.92 | 20.27 | 11.48 | 2.04 |
| copy | 2 | 8 | stillimage | 1 | 5.92 | 20.28 | 11.44 | 1.98 |
| copy | 2 | 10 | off | 1 | 5.91 | 20.32 | 11.69 | 2.03 |
| copy | 2 | 10 | stillimage | 1 | 5.90 | 20.34 | 11.69 | 1.98 |
| copy | 3 | auto | off | 1 | 9.36 | 19.24 | 15.94 | 2.03 |
| copy | 3 | auto | stillimage | 1 | 9.34 | 19.27 | 16.10 | 1.98 |
| copy | 3 | 4 | off | 1 | 9.16 | 19.65 | 14.97 | 2.03 |
| copy | 3 | 4 | stillimage | 1 | 9.14 | 19.70 | 15.01 | 1.98 |
| copy | 3 | 6 | off | 1 | 9.24 | 19.48 | 15.12 | 2.03 |
| copy | 3 | 6 | stillimage | 1 | 9.26 | 19.45 | 15.17 | 1.98 |
| copy | 3 | 8 | off | 1 | 9.25 | 19.45 | 15.12 | 2.04 |
| copy | 3 | 8 | stillimage | 1 | 9.24 | 19.48 | 15.15 | 1.98 |
| copy | 3 | 10 | off | 1 | 9.26 | 19.44 | 15.51 | 2.03 |
| copy | 3 | 10 | stillimage | 1 | 9.27 | 19.42 | 15.55 | 1.98 |
| copy | 4 | auto | off | 1 | 12.74 | 18.84 | 17.04 | 2.03 |
| copy | 4 | auto | stillimage | 1 | 12.79 | 18.77 | 17.06 | 1.98 |
| copy | 4 | 4 | off | 1 | 12.50 | 19.20 | 16.21 | 2.03 |
| copy | 4 | 4 | stillimage | 1 | 12.49 | 19.22 | 16.22 | 1.98 |
| copy | 4 | 6 | off | 1 | 12.62 | 19.01 | 16.65 | 2.03 |
| copy | 4 | 6 | stillimage | 1 | 12.64 | 18.98 | 16.66 | 1.98 |
| copy | 4 | 8 | off | 1 | 12.63 | 19.01 | 16.63 | 2.04 |
| copy | 4 | 8 | stillimage | 1 | 12.63 | 19.00 | 16.58 | 1.98 |
| copy | 4 | 10 | off | 1 | 12.65 | 18.97 | 16.68 | 2.03 |
| copy | 4 | 10 | stillimage | 1 | 12.65 | 18.97 | 16.67 | 1.98 |

## Burn pilot q300_off（burn-pilot-q300_off.csv）

| audio | workers | threads | tune | n | wall_s(median) | xRT_aggregate(median) | effective_cores(median) | out_MB(median) |
|---|---|---|---|---|---|---|---|---|
| copy | 1 | 10 | off | 1 | 13.89 | 21.60 | 7.01 | 9.81 |

## Burn pilot q300_still（burn-pilot-q300_still.csv）

| audio | workers | threads | tune | n | wall_s(median) | xRT_aggregate(median) | effective_cores(median) | out_MB(median) |
|---|---|---|---|---|---|---|---|---|
| copy | 1 | 10 | stillimage | 1 | 13.91 | 21.57 | 7.03 | 9.56 |

## Burn pilot w1fine（burn-pilot-w1fine.csv）

| audio | workers | threads | tune | n | wall_s(median) | xRT_aggregate(median) | effective_cores(median) | out_MB(median) |
|---|---|---|---|---|---|---|---|---|
| copy | 1 | 8 | off | 2 | 14.11 | 21.26 | 6.60 | 9.81 |
| copy | 1 | 10 | off | 2 | 13.86 | 21.64 | 7.04 | 9.81 |
| copy | 1 | 12 | off | 2 | 13.84 | 21.68 | 7.16 | 9.81 |
| copy | 1 | 14 | off | 2 | 13.88 | 21.62 | 7.17 | 9.81 |
| copy | 1 | 16 | off | 2 | 13.85 | 21.66 | 7.19 | 9.81 |

## Burn pilot w2check（burn-pilot-w2check.csv）

| audio | workers | threads | tune | n | wall_s(median) | xRT_aggregate(median) | effective_cores(median) | out_MB(median) |
|---|---|---|---|---|---|---|---|---|
| copy | 2 | 4 | off | 2 | 28.69 | 20.91 | 10.54 | 9.81 |

## ASR full opt-w3t4（asr-full-opt-w3t4.csv）

| label | workers | threads | n | wall_s(median) | xRT(median) | effective_cores(median) | xRT_per_core(median) |
|---|---|---|---|---|---|---|---|
| opt-w3t4 | 3 | 4 | 2 | 107.52 | 148.31 | 18.18 | 8.16 |

## ASR full ref-w1t4（asr-full-ref-w1t4.csv）

| label | workers | threads | n | wall_s(median) | xRT(median) | effective_cores(median) | xRT_per_core(median) |
|---|---|---|---|---|---|---|---|
| ref-w1t4 | 1 | 4 | 1 | 219.19 | 72.74 | 6.88 | 10.57 |

## Burn full opt-w1t10-still-copy-r3（burn-full-opt-w1t10-still-copy-r3.csv）

| label | workers | threads | tune | audio | n | wall_s(median) | xRT(median) | effective_cores(median) | xRT_per_core(median) | out_total_mb(median) |
|---|---|---|---|---|---|---|---|---|---|---|
| opt-w1t10-still-copy-r3 | 1 | 10 | stillimage | copy | 1 | 738.80 | 21.58 | 7.24 | 2.98 | 440.03 |

## Burn full opt-w1t10-still-copy（burn-full-opt-w1t10-still-copy.csv）

| label | workers | threads | tune | audio | n | wall_s(median) | xRT(median) | effective_cores(median) | xRT_per_core(median) | out_total_mb(median) |
|---|---|---|---|---|---|---|---|---|---|---|
| opt-w1t10-still-copy | 1 | 10 | stillimage | copy | 2 | 752.41 | 21.20 | 7.19 | 2.95 | 440.03 |

## Burn full ref-w1auto-off-aac160（burn-full-ref-w1auto-off-aac160.csv）

| label | workers | threads | tune | audio | n | wall_s(median) | xRT(median) | effective_cores(median) | xRT_per_core(median) | out_total_mb(median) |
|---|---|---|---|---|---|---|---|---|---|---|
| ref-w1auto-off-aac160 | 1 | auto | off | aac160 | 1 | 739.38 | 21.56 | 8.18 | 2.64 | 573.90 |

## 监控峰值（monitor.csv）

| stage | samples | peak_load1 | max_busy% | avg_freq | max_pkg_temp | max_temp | max_fan |
|---|---|---|---|---|---|---|---|
| asr-pilot:single:p08:T4:r1 | 20 | 4.5 | 40.5 | 2475.4 | 72.0 | 74.0 | 2800.0 |
| asr-pilot:single:p08:T6:r1 | 19 | 5.7 | 50.2 | 2859.1 | 77.0 | 77.0 | 3200.0 |
| asr-pilot:single:p08:T8:r1 | 17 | 7.3 | 61.3 | 3193.4 | 79.0 | 80.0 | 3500.0 |
| asr-pilot:single:p08:T10:r1 | 18 | 8.5 | 65.6 | 3236.6 | 78.0 | 78.0 | 3500.0 |
| asr-pilot:single:p08:T4:r2 | 20 | 8.5 | 35.7 | 2340.1 | 79.0 | 80.0 | 3500.0 |
| asr-pilot:single:p08:T6:r2 | 18 | 8.6 | 45.6 | 2587.6 | 73.0 | 76.0 | 3500.0 |
| asr-pilot:single:p08:T8:r2 | 17 | 9.1 | 55.7 | 3031.7 | 75.0 | 76.0 | 3500.0 |
| asr-pilot:single:p08:T10:r2 | 18 | 10.1 | 66.0 | 3188.0 | 75.0 | 75.0 | 3500.0 |
| asr-pilot:batch:2w4e:T4:r1 | 56 | 12.4 | 71.8 | 3477.0 | 84.0 | 84.0 | 4000.0 |
| asr-pilot:batch:3w4e:T4:r1 | 54 | 16.4 | 100.0 | 3218.1 | 84.0 | 84.0 | 4000.0 |
| asr-pilot:batch:4w4e:T4:r1 | 61 | 22.2 | 100.0 | 3381.1 | 83.0 | 84.0 | 3600.0 |
| burn-pilot:matrix:1w:autot:off:copy:r1 | 4 | 15.7 | 44.0 | 3798.8 | 68.0 | 70.0 | 2700.0 |
| burn-pilot:matrix:1w:autot:stillimage:copy:r1 | 3 | 14.8 | 38.5 | 3561.0 | 68.0 | 70.0 | 2600.0 |
| burn-pilot:matrix:1w:4t:off:copy:r1 | 4 | 14.8 | 24.2 | 3228.5 | 70.0 | 70.0 | 2400.0 |
| burn-pilot:matrix:1w:4t:stillimage:copy:r1 | 4 | 14.1 | 26.3 | 3306.8 | 70.0 | 70.0 | 2600.0 |
| burn-pilot:matrix:1w:6t:off:copy:r1 | 3 | 13.5 | 34.8 | 3523.7 | 69.0 | 70.0 | 3000.0 |
| burn-pilot:matrix:1w:6t:stillimage:copy:r1 | 3 | 13.5 | 34.3 | 3702.7 | 67.0 | 67.0 | 3000.0 |
| burn-pilot:matrix:1w:8t:off:copy:r1 | 3 | 12.7 | 34.4 | 3836.0 | 67.0 | 67.0 | 3000.0 |
| burn-pilot:matrix:1w:8t:stillimage:copy:r1 | 3 | 11.9 | 34.7 | 3517.7 | 69.0 | 70.0 | 3000.0 |
| burn-pilot:matrix:1w:10t:off:copy:r1 | 3 | 11.9 | 36.8 | 3437.3 | 65.0 | 66.0 | 3000.0 |
| burn-pilot:matrix:1w:10t:stillimage:copy:r1 | 3 | 11.5 | 37.1 | 3309.7 | 68.0 | 68.0 | 3000.0 |
| burn-pilot:matrix:2w:autot:off:copy:r1 | 6 | 11.5 | 61.9 | 4028.3 | 66.0 | 66.0 | 3000.0 |
| burn-pilot:matrix:2w:autot:stillimage:copy:r1 | 6 | 11.3 | 61.4 | 4154.3 | 68.0 | 68.0 | 3000.0 |
| burn-pilot:matrix:2w:4t:off:copy:r1 | 6 | 11.0 | 55.6 | 4154.8 | 70.0 | 72.0 | 3000.0 |
| burn-pilot:matrix:2w:4t:stillimage:copy:r1 | 6 | 11.1 | 56.2 | 4088.7 | 70.0 | 70.0 | 3000.0 |
| burn-pilot:matrix:2w:6t:off:copy:r1 | 6 | 11.1 | 61.0 | 4097.2 | 70.0 | 70.0 | 3000.0 |
| burn-pilot:matrix:2w:6t:stillimage:copy:r1 | 6 | 11.0 | 61.1 | 4065.2 | 70.0 | 70.0 | 3000.0 |
| burn-pilot:matrix:2w:8t:off:copy:r1 | 6 | 11.0 | 61.5 | 4098.0 | 70.0 | 70.0 | 3000.0 |
| burn-pilot:matrix:2w:8t:stillimage:copy:r1 | 6 | 11.5 | 61.2 | 4025.5 | 72.0 | 72.0 | 3000.0 |
| burn-pilot:matrix:2w:10t:off:copy:r1 | 6 | 11.9 | 63.0 | 4109.3 | 70.0 | 70.0 | 3000.0 |
| burn-pilot:matrix:2w:10t:stillimage:copy:r1 | 6 | 11.9 | 62.8 | 4202.0 | 71.0 | 71.0 | 3000.0 |
| burn-pilot:matrix:3w:autot:off:copy:r1 | 10 | 15.1 | 86.6 | 4294.7 | 72.0 | 72.0 | 3000.0 |
| burn-pilot:matrix:3w:autot:stillimage:copy:r1 | 10 | 20.0 | 86.8 | 4228.5 | 72.0 | 72.0 | 3000.0 |
| burn-pilot:matrix:3w:4t:off:copy:r1 | 9 | 20.0 | 80.3 | 4300.4 | 79.0 | 79.0 | 3000.0 |
| burn-pilot:matrix:3w:4t:stillimage:copy:r1 | 9 | 19.6 | 80.4 | 4204.7 | 78.0 | 78.0 | 3500.0 |
| burn-pilot:matrix:3w:6t:off:copy:r1 | 10 | 19.9 | 81.6 | 4214.1 | 72.0 | 72.0 | 3500.0 |
| burn-pilot:matrix:3w:6t:stillimage:copy:r1 | 10 | 20.7 | 81.3 | 4320.0 | 72.0 | 72.0 | 3500.0 |
| burn-pilot:matrix:3w:8t:off:copy:r1 | 10 | 21.5 | 81.1 | 4296.2 | 73.0 | 73.0 | 3500.0 |
| burn-pilot:matrix:3w:8t:stillimage:copy:r1 | 10 | 22.0 | 81.0 | 4370.7 | 71.0 | 72.0 | 3500.0 |
| burn-pilot:matrix:3w:10t:off:copy:r1 | 10 | 21.9 | 83.0 | 4328.6 | 71.0 | 72.0 | 3500.0 |
| burn-pilot:matrix:3w:10t:stillimage:copy:r1 | 10 | 22.6 | 83.5 | 4323.0 | 71.0 | 72.0 | 3500.0 |
| burn-pilot:matrix:4w:autot:off:copy:r1 | 13 | 24.5 | 91.6 | 4323.5 | 72.0 | 72.0 | 3500.0 |
| burn-pilot:matrix:4w:autot:stillimage:copy:r1 | 13 | 29.0 | 91.3 | 4319.0 | 72.0 | 72.0 | 3500.0 |
| burn-pilot:matrix:4w:4t:off:copy:r1 | 13 | 29.0 | 86.2 | 4373.5 | 74.0 | 74.0 | 3000.0 |
| burn-pilot:matrix:4w:4t:stillimage:copy:r1 | 13 | 26.5 | 85.9 | 4341.4 | 74.0 | 74.0 | 3500.0 |
| burn-pilot:matrix:4w:6t:off:copy:r1 | 13 | 25.7 | 88.3 | 4345.9 | 73.0 | 74.0 | 3500.0 |
| burn-pilot:matrix:4w:6t:stillimage:copy:r1 | 13 | 25.9 | 88.2 | 4327.2 | 72.0 | 72.0 | 3500.0 |
| burn-pilot:matrix:4w:8t:off:copy:r1 | 13 | 25.9 | 88.3 | 4316.6 | 72.0 | 72.0 | 3500.0 |
| burn-pilot:matrix:4w:8t:stillimage:copy:r1 | 13 | 25.4 | 88.3 | 4351.5 | 72.0 | 72.0 | 3500.0 |
| burn-pilot:matrix:4w:10t:off:copy:r1 | 13 | 25.6 | 88.7 | 4360.4 | 71.0 | 72.0 | 3500.0 |
| burn-pilot:matrix:4w:10t:stillimage:copy:r1 | 13 | 25.6 | 89.0 | 4376.3 | 71.0 | 72.0 | 3500.0 |
| burn-pilot:finalists300:1w:4t:off:copy:r1 | 17 | 9.3 | 25.1 | 3746.8 | 74.0 | 74.0 | 3000.0 |
| burn-pilot:finalists300:1w:8t:off:copy:r1 | 14 | 7.7 | 35.5 | 4057.9 | 70.0 | 70.0 | 3000.0 |
| burn-pilot:finalists300:1w:10t:off:copy:r1 | 14 | 7.4 | 38.1 | 4059.2 | 69.0 | 70.0 | 3000.0 |
| burn-pilot:finalists300:2w:4t:off:copy:r1 | 29 | 9.1 | 56.5 | 4426.4 | 78.0 | 78.0 | 3200.0 |
| burn-pilot:finalists300:2w:8t:off:copy:r1 | 29 | 10.9 | 63.0 | 4370.7 | 73.0 | 74.0 | 3500.0 |
| burn-pilot:finalists300:2w:10t:off:copy:r1 | 29 | 11.7 | 63.3 | 4347.3 | 72.0 | 72.0 | 3100.0 |
| burn-pilot:finalists300:3w:4t:off:copy:r1 | 45 | 15.9 | 80.5 | 4471.9 | 74.0 | 74.0 | 3500.0 |
| burn-pilot:finalists300:3w:8t:off:copy:r1 | 45 | 17.6 | 82.0 | 4485.0 | 73.0 | 74.0 | 3500.0 |
| burn-pilot:finalists300:3w:10t:off:copy:r1 | 46 | 21.2 | 83.6 | 4469.0 | 74.0 | 74.0 | 3500.0 |
| burn-pilot:finalists300:4w:4t:off:copy:r1 | 61 | 22.3 | 86.5 | 4460.0 | 77.0 | 77.0 | 3500.0 |
| burn-pilot:finalists300:4w:8t:off:copy:r1 | 62 | 24.6 | 88.2 | 4470.7 | 73.0 | 74.0 | 3500.0 |
| burn-pilot:finalists300:4w:10t:off:copy:r1 | 62 | 27.9 | 89.1 | 4480.5 | 73.0 | 73.0 | 3500.0 |
| burn-pilot:w1fine:1w:8t:off:copy:r1 | 15 | 13.3 | 41.1 | 4071.6 | 70.0 | 70.0 | 2500.0 |
| burn-pilot:w1fine:1w:10t:off:copy:r1 | 14 | 11.9 | 38.1 | 3975.6 | 71.0 | 72.0 | 3000.0 |
| burn-pilot:w1fine:1w:12t:off:copy:r1 | 14 | 11.0 | 38.3 | 3955.1 | 71.0 | 71.0 | 3000.0 |
| burn-pilot:w1fine:1w:14t:off:copy:r1 | 14 | 10.1 | 38.4 | 3947.9 | 71.0 | 71.0 | 3000.0 |
| burn-pilot:w1fine:1w:16t:off:copy:r1 | 14 | 9.8 | 38.6 | 4004.5 | 71.0 | 71.0 | 3000.0 |
| burn-pilot:w1fine:1w:8t:off:copy:r2 | 14 | 9.3 | 35.4 | 4171.4 | 69.0 | 70.0 | 3000.0 |
| burn-pilot:w1fine:1w:10t:off:copy:r2 | 14 | 8.5 | 37.7 | 4146.1 | 70.0 | 72.0 | 3000.0 |
| burn-pilot:w1fine:1w:12t:off:copy:r2 | 14 | 8.4 | 38.8 | 3963.1 | 70.0 | 70.0 | 3000.0 |
| burn-pilot:w1fine:1w:14t:off:copy:r2 | 14 | 8.4 | 40.1 | 3978.1 | 73.0 | 74.0 | 3000.0 |
| burn-pilot:w1fine:1w:16t:off:copy:r2 | 14 | 8.4 | 38.9 | 3936.3 | 73.0 | 74.0 | 3000.0 |
| burn-pilot:w2check:2w:4t:off:copy:r1 | 29 | 8.5 | 56.9 | 4443.4 | 74.0 | 74.0 | 3500.0 |
| burn-pilot:w2check:2w:4t:off:copy:r2 | 29 | 9.3 | 56.4 | 4425.5 | 74.0 | 76.0 | 3500.0 |
| burn-pilot:abba_copy1:1w:10t:off:copy:r1 | 15 | 8.1 | 42.3 | 4045.4 | 72.0 | 72.0 | 2600.0 |
| burn-pilot:abba_aac1:1w:10t:off:aac160:r1 | 15 | 8.1 | 45.7 | 4101.7 | 82.0 | 84.0 | 3000.0 |
| burn-pilot:abba_aac2:1w:10t:off:aac160:r1 | 14 | 8.2 | 42.4 | 4004.3 | 76.0 | 78.0 | 3000.0 |
| burn-pilot:abba_copy2:1w:10t:off:copy:r1 | 14 | 8.4 | 38.0 | 4057.4 | 71.0 | 72.0 | 3000.0 |
| burn-pilot:q300_off:1w:10t:off:copy:r1 | 14 | 7.2 | 37.5 | 4007.9 | 69.0 | 70.0 | 2800.0 |
| burn-pilot:q300_still:1w:10t:stillimage:copy:r1 | 14 | 7.3 | 37.9 | 3949.3 | 69.0 | 70.0 | 2500.0 |
| asr-full:opt-w3t4:r1 | 106 | 18.3 | 100.0 | 3635.8 | 83.0 | 84.0 | 4000.0 |
| asr-full:opt-w3t4:r2 | 106 | 20.6 | 100.0 | 3623.8 | 84.0 | 86.0 | 4000.0 |
| asr-full:ref-w1t4:r1 | 218 | 18.9 | 36.4 | 2368.5 | 74.0 | 74.0 | 4000.0 |
| burn-full:opt-w1t10-still-copy:r1 | 733 | 8.2 | 46.2 | 4162.1 | 74.0 | 74.0 | 3000.0 |
| burn-full:opt-w1t10-still-copy:r2 | 758 | 8.0 | 43.6 | 4179.3 | 76.0 | 76.0 | 3000.0 |
| burn-full:ref-w1auto-off-aac160:r1 | 731 | 12.3 | 48.8 | 4257.6 | 82.0 | 82.0 | 3500.0 |
| burn-full:opt-w1t10-still-copy-r3:r1 | 732 | 12.1 | 39.3 | 4183.5 | 73.0 | 73.0 | 3500.0 |

