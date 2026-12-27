# lecture-video-subtitles — 讲课视频字幕 + 讲解笔记 skill

本地转写（SenseVoice + Silero VAD）→ 分块 AI 校对 → SRT/ASS → 软字幕/硬字幕 MP4 → 抽帧核对 → 讲解笔记。
**macOS（Apple Silicon / Intel）与 Linux 通用**，不依赖联网 API。

## 安装（macOS）

前置：`brew install node ffmpeg`（Node ≥ 18）。

```sh
tar xzf lecture-video-subtitles-skill.tar.gz
sh lecture-video-subtitles/install.sh
```

`install.sh` 会：
1. 把 skill 复制到 `~/.agents/skills/lecture-video-subtitles`（其他 harness 可 `SKILLS_DIR=/path sh install.sh`）
2. 在 skill 目录 `npm install sherpa-onnx-node@1.13.8`（自动匹配 darwin-arm64 / darwin-x64 / linux-x64 / linux-arm64）
3. 下载模型到 `<skill>/models`（约 240MB，默认先 hf-mirror，再 huggingface；`HF_ENDPOINT=...` 可指定主源）
4. 运行 `node scripts/doctor.mjs` 自检

自检重跑：`node ~/.agents/skills/lecture-video-subtitles/scripts/doctor.mjs`

## 使用

把 mp4 给 agent，说"给这个视频配字幕并讲解"即可。完整步骤见 `SKILL.md`，常见问题见 `references/troubleshooting.md`。

## 环境变量

| 变量 | 作用 |
|---|---|
| `SENSEVOICE_MODEL_DIR` | 模型目录（含 `sensevoice-onnx/` 与 `silero/`）；默认 `<skill>/models` |
| `HF_ENDPOINT` / `HF_ENDPOINT_MIRROR` | 模型下载主源 / 备用源 |
| `SEG` | VAD 最长分段秒数，默认 18 |
| `THREADS` | 推理线程数，默认 min(10, CPU核数) |
| `ASS_FONT` | ASS 字幕字体（默认 macOS `PingFang SC`，Linux `Noto Sans CJK SC`） |
| `OUT_ROOT` | 输出根目录（默认 macOS `~/Documents/视频字幕`，Linux 若有 `~/公共` 则用之） |
| `SKILLS_DIR` | 仅 `install.sh`：skill 安装根目录 |

## 卸载

```sh
rm -rf ~/.agents/skills/lecture-video-subtitles
```
