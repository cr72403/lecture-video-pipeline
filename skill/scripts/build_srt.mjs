import { readFileSync, writeFileSync } from 'node:fs'
const segs = JSON.parse(readFileSync('segments.json', 'utf8'))
const HARD = new Set(['。','！','？','!','?'])
const SOFT = new Set(['，','、','；','：',',',';'])
const MAXCH = 21, SOFTCH = 13, MAXDUR = 7
const cues = []
for (const s of segs) {
  const tk = s.tokens, ts = s.ts, du = s.dur
  let cur = null
  const flush = () => { if (cur && cur.text.trim()) cues.push(cur); cur = null }
  for (let i = 0; i < tk.length; i++) {
    const start = s.start + ts[i], end = s.start + ts[i] + (du[i] || 0.2)
    if (!cur) cur = { start, end, text: '' }
    cur.text += tk[i]; cur.end = end
    const len = cur.text.length, last = tk[i]
    const nextTs = i + 1 < tk.length ? s.start + ts[i + 1] : s.end
    if (HARD.has(last) && len >= 4) flush()
    else if (SOFT.has(last) && len >= SOFTCH) flush()
    else if (len >= MAXCH) flush()
    else if (cur.end - cur.start >= MAXDUR) flush()
    else if (nextTs - end > 0.7 && len >= 5) flush()
  }
  flush()
}
// move leading punctuation back to the previous cue
for (let i = 1; i < cues.length; i++) {
  while (/^[，。！？、；：]/.test(cues[i].text)) {
    cues[i-1].text += cues[i].text[0]
    cues[i].text = cues[i].text.slice(1)
  }
}
let prevEnd = -1
const out = []
for (const c of cues) {
  let text = c.text.trim()
  if (!text) continue
  const start = Math.max(c.start, prevEnd + 0.02)
  let end = Math.max(c.end, start + 0.55)
  if (end - start > 8) end = start + 8
  out.push({ start, end, text })
  prevEnd = end
}
const fmt = (t) => {
  const ms = Math.round(t * 1000)
  const h = Math.floor(ms / 3600000), m = Math.floor(ms / 60000) % 60, s = Math.floor(ms / 1000) % 60, r = ms % 1000
  return `${String(h).padStart(2,'0')}:${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')},${String(r).padStart(3,'0')}`
}
writeFileSync('cues.json', JSON.stringify(out, null, 0))
const L = out.map(c => c.text.length)
console.log('cues', out.length, 'avg', (L.reduce((a,b)=>a+b,0)/L.length).toFixed(1), 'max', Math.max(...L))
let txt = ''
for (const c of out) {
  const m = Math.floor(c.start / 60), s = String(Math.floor(c.start % 60)).padStart(2, '0')
  txt += `[${m}:${s}] ${c.text}\n`
}
writeFileSync('transcript.txt', txt)
