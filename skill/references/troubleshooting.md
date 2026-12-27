# 常见问题（macOS / Linux）

| 现象 | 原因与处理 |
|---|---|
| `doctor.mjs` 报缺 ffmpeg/ffprobe | macOS：`brew install ffmpeg`；Linux：`apt install ffmpeg` / `dnf install ffmpeg` |
| `doctor.mjs` 报缺 sherpa-onnx-node 或 `Cannot find module` | 运行 `sh "$SKILL_DIR/scripts/setup.sh"`；确认是在 `$D`（工作目录）下、用脚本的绝对路径运行，而不是把脚本拷贝走 |
| `doctor` 报模型缺失 | `setup.sh` 下载模型（约 240MB）；或 `SENSEVOICE_MODEL_DIR=/已有模型目录`；默认先走 hf-mirror、失败再试 HuggingFace，也可显式设 `HF_ENDPOINT=https://huggingface.co` 指定主源 |
| npm install 网络慢/超时 | 可设 `npm_config_registry=https://registry.npmmirror.com` 再跑 setup；或先手动 `npm i` 再 `sh scripts/setup.sh` |
| Apple Silicon 上 `sherpa-onnx-node` 加载报错 | 确认 Node 是本机 arm64 版本：`node -p process.arch` 应为 `arm64`；x64 Node 需 Rosetta且装 `darwin-x64` 包。建议 `brew install node` |
| `subagent limit reached` | 同时最多 8 个子代理，按 8 个一批派发 |
| 字幕出现"…的形 / 式，告诉我们" | 切分在无标点处截断，`make_final.mjs` 会自动合并；若仍出现检查该行是否含标点，或在笔记里人工修正 srt |
| 某条字幕只有"，" | 纯标点条目，`make_final.mjs` 已过滤；老流程需手动删 |
| 烧录很慢 | 用 `-preset veryfast`；AV1 源片解码是瓶颈，不要用 `-c:v copy` 加滤镜（不允许）；Intel Mac 会比 Apple Silicon 慢 |
| 烧录后的字幕字体不对/不显示 | ASS 默认 macOS `PingFang SC`、Linux `Noto Sans CJK SC`；可用 `ASS_FONT="Hiragino Sans GB"` 等覆盖后重跑 `make_final.mjs` 再烧录 |
| 软字幕在手机上看不到 | 手机播放器常不支持 mov_text，发硬字幕版 |
| 视频实际内容比标题少 | B 站合集常按章节拆分，如"3 小时速成"只含第一章；在笔记顶部注明范围 |
| 讲师口误与板书不一致 | 字幕按原话保留，讲解笔记里注明"板书为 -csc²x，讲师说成 csc²x" |
| 时间轴/序号错乱 | 检查 `fixed` 块行数是否与 `chunks` 一致（不要手动增删行，用 `make_final.mjs` 的校验原样退出） |
| 中文路径/文件名有问题 | 工作目录名尽量避免冒号 `:` 和 `/`；命令里路径一律加双引号 |
| 需要卸载 | 删除 skill 目录（`~/.agents/skills/lecture-video-subtitles`）即可；模型与 node_modules 都在该目录内 |
