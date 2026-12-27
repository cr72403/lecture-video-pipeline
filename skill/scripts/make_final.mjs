// 合并 fixed/chunkN.txt → 重切分 → 生成 srt/ass/转写全文
// 用法：node make_final.mjs <输出前缀> <ASS 标题>
import { readFileSync, writeFileSync, readdirSync } from 'node:fs'
const OUT = process.argv[2] || '字幕'
const TITLE = process.argv[3] || OUT
// 字体：macOS 用苹方，Linux 用 Noto Sans CJK；可用 ASS_FONT 覆盖
const FONT = process.env.ASS_FONT || (process.platform === 'darwin' ? 'PingFang SC' : 'Noto Sans CJK SC')
const FONT_SIZE = process.env.ASS_FONT_SIZE || 54

const cues = JSON.parse(readFileSync('cues.json', 'utf8'))

// 1) 收集并校验 fixed 块
const files = readdirSync('fixed').filter(f => /^chunk\d+\.txt$/.test(f))
  .sort((a, b) => parseInt(a.match(/\d+/)[0]) - parseInt(b.match(/\d+/)[0]))
const rows = []
for (const f of files) {
  const lines = readFileSync('fixed/' + f, 'utf8').split('\n').filter(l => l.trim() !== '')
  for (const line of lines) {
    const p = line.indexOf('|')
    if (p < 0) throw new Error(`${f}: bad line ${JSON.stringify(line.slice(0, 30))}`)
    rows.push({ id: parseInt(line.slice(0, p)), text: line.slice(p + 1) })
  }
}
if (rows.length !== cues.length) throw new Error(`count mismatch fixed=${rows.length} cues=${cues.length}`)
rows.forEach((r, i) => { if (r.id !== i + 1) throw new Error(`id mismatch at ${i}: ${r.id}`) })
writeFileSync('fixed_all.json', JSON.stringify(rows, null, 1))

// 2) 重切分：把下一行开头的 1-4 字碎片并回上一行，整句跨行则合并
let items = cues.map((c, i) => ({ start: c.start, end: c.end, text: rows[i].text }))
const END_P = /[。，、；：？！]$/
const MAXLEN = 26, MAXDUR = 7
const out = []
let merged = 0, moved = 0, left = 0
for (let i = 0; i < items.length; i++) {
  const cur = items[i], next = items[i + 1]
  if (next && !END_P.test(cur.text)) {
    const m = next.text.match(/^(.{1,4}?)([，。、；：？！])/)
    if (m) {
      const frag = m[0]
      const rest = next.text.slice(frag.length)
      const total = cur.text.length + next.text.length
      const dur = next.end - cur.start
      if (total <= MAXLEN && dur <= MAXDUR) {
        out.push({ start: cur.start, end: next.end, text: cur.text + next.text })
        merged++; i++; continue
      }
      if (cur.text.length + frag.length <= MAXLEN && rest.length >= 6) {
        out.push({ start: cur.start, end: cur.end, text: cur.text + frag })
        out.push({ start: next.start, end: next.end, text: rest })
        moved++; i++; continue
      }
      left++
    }
  }
  out.push(cur)
}
// 清理：纯标点条目删除；句首标点并回上一条
for (let i = out.length - 1; i >= 0; i--) {
  if (!/[\u4e00-\u9fa5A-Za-z0-9]/.test(out[i].text)) out.splice(i, 1)
}
for (let i = 1; i < out.length; i++) {
  while (/^[，。、；：？！]/.test(out[i].text)) {
    out[i - 1].text += out[i].text[0]
    out[i].text = out[i].text.slice(1)
  }
}
const maxLen = Math.max(...out.map(o => o.text.length))
const chars = out.reduce((a, c) => a + c.text.length, 0)
const badPunct = out.filter(o => /^[，。、；：？！]/.test(o.text)).length
let prev = -1
for (const it of out) {
  if (!it.text.trim()) throw new Error('empty cue')
  if (it.start < prev - 0.001) throw new Error('non-monotonic: ' + it.text)
  prev = it.end
}
writeFileSync('items_final.json', JSON.stringify(out, null, 1))

// 3) 输出
const srtFmt = (t) => {
  const ms = Math.round(t * 1000)
  const h = Math.floor(ms / 3600000), m = Math.floor(ms / 60000) % 60, s = Math.floor(ms / 1000) % 60, r = ms % 1000
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')},${String(r).padStart(3, '0')}`
}
const assFmt = (t) => {
  const cs = Math.round(t * 100)
  const h = Math.floor(cs / 360000), m = Math.floor(cs / 6000) % 60, s = Math.floor(cs / 100) % 60, c = cs % 100
  return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}.${String(c).padStart(2, '0')}`
}
writeFileSync(`${OUT}.srt`, out.map((c, i) => `${i + 1}\n${srtFmt(c.start)} --> ${srtFmt(c.end)}\n${c.text}\n`).join('\n'))
const head = `[Script Info]
Title: ${TITLE}
ScriptType: v4.00+
PlayResX: 1620
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,${FONT},${FONT_SIZE},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,2,60,60,46,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
`
writeFileSync(`${OUT}.ass`, head + out.map(c => `Dialogue: 0,${assFmt(c.start)},${assFmt(c.end)},Default,,0,0,0,,${c.text}`).join('\n') + '\n')
writeFileSync('转写全文_校对版.txt', out.map(c => {
  const m = Math.floor(c.start / 60), s = String(Math.floor(c.start % 60)).padStart(2, '0')
  return `[${m}:${s}] ${c.text}`
}).join('\n') + '\n')
console.log(JSON.stringify({ files: files.length, cues: out.length, merged, moved, left, maxLen, chars, badPunct, filename: OUT }))
