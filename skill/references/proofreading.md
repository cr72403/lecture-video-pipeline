# 字幕校对参考（分块 + 子代理）

## 为什么分块

ASR（SenseVoice）对讲课视频的漏识别/同音字（"钢体"→"刚体"、"光秤差"→"光程差"、"喝定律"→"荷特定律"）必须人工/LLM 校对，否则字幕和专业笔记不可用。整段发给一个大模型容易漏行、改坏时间轴结构，所以：**按 200 行切块，每块独立校对，结果落盘，主代理只读一行状态**。

## 切块与派发

```sh
node -e '
const fs=require("fs");const cues=JSON.parse(fs.readFileSync("cues.json","utf8"));
const PER=200;fs.mkdirSync("chunks",{recursive:true});fs.mkdirSync("fixed",{recursive:true});
let n=0;for(let i=0;i<cues.length;i+=PER){n++;fs.writeFileSync(`chunks/chunk${n}.txt`,
 cues.slice(i,i+PER).map((c,j)=>`${i+j+1}|${c.text}`).join("\n")+"\n");}
console.log("cues",cues.length,"chunks",n);'
```

- 每块 150–200 行；太少浪费调度，太多子代理容易漏行。
- 块文件格式 `序号|文本`，序号全局连续（从 A 到 A+M-1），共 M 行。
- 同时最多 8 个 subagent（按 8 个一组派发，等待整组完成再派下一组；超过会报 `subagent limit reached`）。
- 子代理只归一行：`chunkN done <改动行数>`，不要回传正文。

## 提示词模板

```
你是《XXX》视频字幕校对员。任务是修正 ASR 转写稿的错字和数学/物理写法。

输入文件：<D>/chunks/chunkN.txt
每行格式 `序号|文本`（序号从 A 开始连续，共 M 行）。本视频主题：<一句话主题 + 关键术语>。

规则：
1. 只修正错字/同音字、术语、符号写法。不改口语，不删词、不合并、不拆分行。
2. 输出行数、序号、顺序必须与输入完全一致，格式 `序号|文本`。
3. 常见错字：<列 5-10 个本主题的高频误识别>。
4. 符号写法统一：<列公式与单位写法>。
5. 拿不准的保留原样，不要臆造。
6. 结果写入 <D>/fixed/chunkN.txt（UTF-8，LF 换行）。完成后只回复一行：`chunkN done <改动行数>`。
```

- 每块提示词必须带**本视频专属术语表**（通用规则效果差很多）。例：数学课 `洛必达→洛必达法则`、`的塔→delta`；物理课 `钢体→刚体`、`工程差→光程差`、`明文→明纹`、`竭尽数→截止频率`、`干涉条纹→条纹间距`。
- 符号统一：`x²`/`x^2`、`f'(x)`、单位 `m/s`、希腊字母 `λ μ ν ω θ Δ`；口误（讲师说错）按原话保留，在讲解笔记里注明。
- 区块派发示例（顺序发，一次 8 个）：`subagent(description="校对 v1-c1", prompt=<模板，填 chunk1、A=1、M=...)`；主代理不必提前读 chunk 内容。

## 合并校验（`make_final.mjs` 自动做）

- `fixed/chunk*.txt` 按数字排序，行数必须等于 `cues.length`，序号必须 1..N 连续；任一不符直接报错。
- 之后做重切分：下一行开头 1–4 字碎片并回上一行、整句跨行合并、纯标点条目删除、句首标点并回上一条。

## 没有子代理能力时的降级

1. 主代理自己逐块读 `chunks/chunkN.txt`，就地输出 `fixed/chunkN.txt`（严格保持行数/序号，宁可保留原样也不臆造）。
2. 即使只做"术语/公式表批量替换"，也比不校对强。
3. 实在没有校对预算：可以先跳过第 5 步，直接用 `cues.json` 生成 —— 但需要把 `fixed` 当作 cues 原样落盘：
   ```sh
   node -e 'const fs=require("fs");const cs=JSON.parse(fs.readFileSync("cues.json","utf8"));fs.mkdirSync("fixed",{recursive:true});const P=200;let n=0;for(let i=0;i<cs.length;i+=P){n++;fs.writeFileSync(`fixed/chunk${n}.txt`,cs.slice(i,i+P).map((c,j)=>`${i+j+1}|${c.text}`).join("\n")+"\n");}'
   ```
   然后在讲解笔记/交付说明里明确注明"字幕未校对（ASR 原样）"。
