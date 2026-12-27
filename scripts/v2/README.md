# scripts/v2 — V2 参考脚本

这些是把 `docs/V2-improved.md` 的改法落成的可运行脚本，默认路径保守、不改变 V1 产物格式。

## run_asr_parallel.sh

```sh
scripts/v2/run_asr_parallel.sh <工作目录1> [<工作目录2> ...]
# 环境变量：MAX_PARALLEL=2（默认），THREADS_PER_PROC=4（默认），SKILL_DIR=...
```

- 每个目录内必须已有 `audio16k.wav`（由 V1 的 ffmpeg 抽取步骤生成）。
- 每个目录跑完输出一行 `OK <目录> | THREADS=4 | done: N segs, speech X min, wall Y s | real Zs`。
- 验证依据：p08 整集 `THREADS=4` 18.25 s（78.2x）vs `THREADS=10` 22.90 s（62.3x），`segments.json` 完全一致；双进程 p08+p07 合计 41 s。**转写阶段不要同时跑烧录。**

## burn_hardsub_v2.sh

```sh
# 默认：libx264 veryfast crf21 + -c:a copy
scripts/v2/burn_hardsub_v2.sh <工作目录> <NAME>

# 可选：VideoToolbox（仅低 CPU 占用场景；本批静态课件上更慢、更大）
BURN_ENCODER=vt scripts/v2/burn_hardsub_v2.sh <工作目录> <NAME>
BURN_ENCODER=vt_hevc VT_Q=60 scripts/v2/burn_hardsub_v2.sh <工作目录> <NAME>
```

- 输入 `工作文件/input.mp4`（或目录下 `input.mp4`）与 `<NAME>.ass`；输出 `<NAME>_硬字幕.mp4`（`OUT_DIR` 可覆盖）。
- 默认与 V1 唯一区别是 `-c:a copy`（源 AAC 87–123 kbps 原样保留；9 集整批验证通过）。
- 脚本最后打印 `BURN_V2 DONE ...` 并核对源/输出时长与音视频 codec。
- **同一时刻只烧 1 集**：两个 x264 在 10 核 M4 上互抢 CPU，速度从 26–28x 掉到约 17x。脚本已内建 `mkdir` 互斥锁（默认 `${TMPDIR:-/tmp}/lecture-video-pipeline-burn.lock`，`BURN_LOCK_DIR` 可覆盖）：同时启动第二个会打印等待提示并自动串行执行；stale pid 会自动清理。

## finish_episode_v2.sh

```sh
# 在工作目录下执行（目录内已有校验通过的 fixed/、<NAME>.ass/.srt、input.mp4）
bash scripts/v2/finish_episode_v2.sh <NAME>
```

- 依次执行：`make_final.mjs` → 软字幕 MP4（`mov_text`, `chi`）→ `burn_hardsub_v2.sh`（默认 x264 + `-c:a copy`）→ 抽帧 `工作文件/frame_check_600.jpg` → 向 `处理阶段.log` 追加 `VERIFY_V2` 行。
- 运行前先用 `validate_fixed.js` 确认所有 `fixed/chunk*.txt` 行数/序号齐全；本批出现过 subagent 先回 done 但文件未落盘，校验能拦住。
- 2026-12-27 用它在《大学物理》9 集 / 5h03m 上全量跑通，见 `docs/V2-verification-daxuewuli.md`。
