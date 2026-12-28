# V3 执行计划（先规划、评估修正，再优化后实测）

状态：Linux 侧 P0–P4 已完成（2026-12-28；ASR 选定 `workers=3 × T=4`，单进程最优 `T=8`；烧录选定 `workers=1 × threads=10 × tune=stillimage × audio=copy`）；详见 `bench-v3/linux/BENCH-V3-REPORT.md`。Mac 侧 V3 尚未运行，待 Mac 用同一脚本完成后合并。  
范围：本轮先在 Linux（Ultra 7 255HX）上完成优化与实测；Mac 侧由同一脚本在 M4 上运行后合并。  
原则：不直接照抄 `V3-optimization.md` 的原始步骤；先修正其中的口径/协议问题，实现可复现脚本，跑小样本校准，确定最优配置后再跑完整 8 集。

## 1. 对原 V3 方案的评估与修正

| 原方案问题 | 修正 |
|---|---|
| 旧 Mac/Linux 输入并非同一文件（Linux 是重新下载，仅 p03 字节一致；Mac 的 V2 84.6x 还是另一批 9 集大学物理） | V3 以**同一批 8 集**为准；每轮记录输入 SHA256。Linux 侧无法读取 Mac 原文件，Mac 跑 V3 时必须核对 `env.json` 里的 `input_sha256`；不一致则标为“不同输入”，不混用旧数字 |
| 原方案把 V2 烧录慢 9.5% 归因于音频编码对比不清 | 旧数据里 p02/p03/p06/p08 两版差异都集中在并发调度尾波，p01/p04/p05/p07 几乎相同；V2 的 `-c:a copy` 预期只影响 <3%。用**烧录试点 ABBA**单独测 `copy` vs `aac160`，不再与线程/workers 混淆 |
| 矩阵口径不一致：正文 threads 列表无 5，示例却写 `4 workers × -threads 5`；Phase 0 缺 `workers=3`；`-threads` 放 `-i` 前只控制解码、放输出侧才控制编码 | 统一矩阵为 `workers ∈ {1,2,3,4} × threads ∈ {auto,4,6,8,10} × tune ∈ {off,stillimage}`，`audio=copy`。显式线程时同时在输入前和解码后加 `-threads N`（解码/编码都封顶）；`auto` 不传线程参数（沿用旧 V1/V2 基线口径）。Phase 0 批量试点用**4 个最短集**（p08,p03,p06,p02）才能区分 workers=2/3/4 |
| `-tune stillimage` 是否损伤质量/体积未定 | 试点输出与默认基线做 SSIM+体积差；若体积膨胀或 SSIM 明显下降则淘汰；完整轮抽帧留证 |
| “Phase 0 各 1 次，第 2 次取稳定值”表述含混 | 明确：ASR 单进程线程扫描每档 2 次（中位数）；批量 workers 扫描 1 次；烧录 40 组合矩阵各 1 次（先热身 1 次不计入）；入围配置再交错重复 3 次取中位数 |
| `Popen` 和 `os.wait4` 混用易二次回收/拿不到退出码；`ru_maxrss` 跨平台单位不同 | 统一由 `os.wait4` 回收并手动设置 `Popen.returncode = os.waitstatus_to_exitcode(status)`，不再调用 `wait/poll`；Linux `ru_maxrss` 为 KB，macOS 转成 KB 记录 |
| Phase 1 全量 ABBA 次数过多（每轮完整 8 集约 10–15 分钟，全量 ABBA 多轮不现实） | 修订：ABBA/重复只用于**试点夹（60s clip）**选配置；完整 8 集对最终最优配置跑 2 次取中位数与稳定差，榜 B 参考配置各跑 1 次；如两轮差异 >3% 再补跑 |
| 软件版本不一致（Mac ffmpeg 9.1/Node 26，Linux 8.0.1/Node 22） | 记录真实路径/版本，不伪称同版；本轮 Linux 先用系统版本完成优化，报告显式标注版本差。后续如需严格同版，可用 `--ffmpeg/--node` 指向同版静态包复跑对比 |
| 原方案未落地脚本、无环境/输入哈希、无监控细节 | 实现 `scripts/benchmark-v3.py`（纯标准库、跨平台），提供 `env / asr-pilot / burn-pilot / asr-full / burn-full / report` |

## 2. 执行步骤

### P0 环境与输入固化
- 记录平台、CPU/核数/内存、内核、Node/ffmpeg/ffprobe、sherpa 版本、CPU governor/EPP、电源策略、模型与 8 集输入 SHA256。
- 基准期间 governor=performance；结束后恢复 powersave。
- 产物目录：`bench-v3/linux/`。

### P1 ASR 校准（pilot）
1. 单进程线程扫描：`p08` 上 `THREADS ∈ {4,6,8,10}`，每档 2 次取中位数；记录 wall/user/sys/eff_cores/采样监控；校验 segments 文本一致性。
2. 批量进程池：4 个最短集 `p08,p03,p06,p02` 上 `workers ∈ {2,3,4}`、`T=4`、LPT 长集优先，各 1 次；比较总 wall 与平均有效核。
3. 选定 V3 最优 ASR 配置与榜 B 固定参考 `workers=1, T=4`。

### P2 烧录校准（pilot）
1. 生成 `p08` 前 60s 的 `clip60.mp4`（仅一次重编码，ASS 用 p08 对应前缀，时间戳一致）。
2. 40 组合矩阵（见上）；每组合跑 `workers` 个并发拷贝，记录 stage_wall、合计 CPU、eff_cores、聚合 xRT、文件大小、退出码。
3. 取吞吐最高且体积/质量可接受的 2–3 个配置，交错重复 3 次；并对最终配置做 `copy` vs `aac160` 交错 ABBA（6 对，取中位数差）。
4. 质量检查：默认基线 vs 入围输出抽帧+SSIM 对比，体积差 <5% 且 SSIM 不显著下降才保留 `stillimage`。

### P3 完整 8 集（Phase 1）
- `asr-full`：最优配置完整 8 集 ×2（中位数，校验两次文本一致性）；榜 B 参考 `1 worker × T=4` ×1。
- `burn-full`：最优配置（tune/threads/workers/audio 由 P2 决定）完整 8 集 ×2；榜 B 参考 `1 worker × threads=auto × tune=off × aac160` ×1。
- 若 2 次差异 >3% 或监控异常，再补 1 次。所有阶段写入 `monitor.csv`（1s 采样：load、CPU 忙碌估计、平均频率、温度、风扇）。

### P4 验收与报告
- 验收：脚本可重跑；所有阶段无超时/异常退出；ASR 两次输出文本一致率记录在案；每个完整输出 ffprobe 验证时长/编码/音轨；抽 5 帧对比；CPU 温度/风扇峰值/频率写入报告。
- 产出 `bench-v3/linux/BENCH-V3-REPORT.md`、CSV、env/inputs、monitor、验证记录。
- 更新 `docs/V3-optimization.md` 的修订口径与结果链接；把脚本/修订/结果提交到独立分支（不直接改 main 历史数据），供 Mac 侧拉取执行。

## 3. 验收清单
- [x] `docs/V3-plan.md` 评审通过（本文件）
- [x] `docs/V3-optimization.md` 同步修订
- [x] `scripts/benchmark-v3.py` 实现并通过 `--help`/语法/小样测试（T=8 单次 p08 冒烟通过）
- [x] P0 环境与输入 SHA256 固化（`bench-v3/linux/env.json`）
- [x] P1 ASR pilot 完成并选定配置（批量 `workers=3 × T=4`：130.0x / 15.65 有效核；单进程 `T=8`：约 85x；文本 SHA256 全部一致）
- [x] P2 烧录 pilot 完成、质量检查、选定配置（`workers=1 × threads=10 × tune=stillimage × audio=copy`；60s 矩阵 40 组全成功，300s 复核 21.6–21.7x 最高；stillimage 体积 −2.59%、SSIM −0.05%；copy 比 aac160 小 8.5%、速度在噪声内）
- [x] P3 完整 8 集 ASR 与烧录（含榜 B）完成：ASR opt `3w×T4` 中位 107.52s / 148.31x / 18.18 核（ref 219.19s / 72.74x）；烧录 opt `1w T10 stillimage copy` 3 次中位 739.68s / 21.56x / 440.03MiB（ref 739.38s / 21.56x / 573.90MiB，体积 −23.3%）；两次烧录差 3.44% 已按规则补跑
- [x] P4 校验、报告、GitHub 分支更新：`bench-v3/linux/BENCH-V3-REPORT.md`、`report-auto.md`、`validation/`、`frame-check-p01.png` 已产出；Linux 数据提交到独立分支 `bench-v3-linux-ultra7-255hx-2026-12-28`；Mac V3 待运行

## 4. 明确的边界
- 不修改输入视频、模型、WeChat/输入法配置；基准期间不并行跑其他重负载任务。
- 不把旧 Mac 数字与 Linux 新数据拼成“同输入对比”；旧数字仅作历史参照。
- 若 Mac 侧未跑，V3 的双平台最终对比只给 Linux 结果 + Mac 运行命令，不代替 Mac 实测。
