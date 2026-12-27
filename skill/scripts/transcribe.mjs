// 本地转写：SenseVoice(int8) + Silero VAD，输出 segments.json
// 用法：在工作目录（含 audio16k.wav）执行 node "<skill>/scripts/transcribe.mjs"
// 环境变量：SEG=18（VAD 最长段秒）、THREADS（V2 默认 min(4, CPU 核数)；实测 4 线程最快）
//           SENSEVOICE_MODEL_DIR（模型目录）、SENSEVOICE_LANG（默认 zh）、SHERPA_REQUIRE_FROM
import { readFileSync, writeFileSync } from 'node:fs'
import { availableParallelism } from 'node:os'
import { loadSherpa, requireModelDir, modelFiles } from './lib/sensevoice.mjs'

const SEG = Number(process.env.SEG || 18)
const THREADS = Number(process.env.THREADS || Math.min(4, availableParallelism()))
const LANG = process.env.SENSEVOICE_LANG || 'zh'
const SR = 16000

const { sherpa, from, version } = loadSherpa()
const base = requireModelDir()
const f = modelFiles(base)
console.error(`sherpa-onnx-node ${version || '(版本未知)'} [${from}]`)
console.error(`models: ${base}`)

const rec = new sherpa.OfflineRecognizer({
  featConfig: { sampleRate: SR, featureDim: 80 },
  modelConfig: {
    senseVoice: { model: f.model, language: LANG, useInverseTextNormalization: 1 },
    tokens: f.tokens,
    numThreads: THREADS, provider: 'cpu', debug: 0,
  },
})
const detector = new sherpa.Vad({
  sileroVad: {
    model: f.vad, threshold: 0.5, minSilenceDuration: 0.35,
    minSpeechDuration: 0.25, maxSpeechDuration: SEG, windowSize: 512,
  },
  sampleRate: SR, numThreads: Math.min(4, THREADS), provider: 'cpu', debug: 0,
}, SEG + 2)

// 解析 WAV（按 RIFF 块扫描，不假设固定 44 字节头）
function readWavSamples(buf) {
  if (buf.toString('ascii', 0, 4) !== 'RIFF' || buf.toString('ascii', 8, 12) !== 'WAVE') {
    throw new Error('audio16k.wav 不是合法 WAV')
  }
  let off = 12
  let start = -1, size = 0
  while (off + 8 <= buf.length) {
    const id = buf.toString('ascii', off, off + 4)
    const sz = buf.readUInt32LE(off + 4)
    if (id === 'fmt ') {
      const fmt = buf.readUInt16LE(off + 8)
      const ch = buf.readUInt16LE(off + 10)
      const rate = buf.readUInt32LE(off + 12)
      if (fmt !== 1) throw new Error(`WAV 需为 PCM（当前 format=${fmt}）`)
      if (ch !== 1) throw new Error(`WAV 需为单声道（当前 ${ch} 声道）`)
      if (rate !== SR) throw new Error(`WAV 需为 ${SR}Hz（当前 ${rate}Hz）`)
    } else if (id === 'data') {
      start = off + 8
      size = Math.min(sz, buf.length - start)
      break
    }
    off += 8 + sz + (sz & 1)
  }
  if (start < 0) throw new Error('WAV 缺少 data 块')
  const n = size >> 1
  const samples = new Float32Array(n)
  for (let i = 0; i < n; i++) samples[i] = buf.readInt16LE(start + i * 2) / 32768
  return samples
}

const wav = readFileSync('audio16k.wav')
const samples = readWavSamples(wav)
const segs = []
const t0 = performance.now()
const decode = (seg) => {
  const stream = rec.createStream()
  stream.acceptWaveform({ sampleRate: SR, samples: seg.samples })
  rec.decode(stream)
  const r = rec.getResult(stream)
  const startSec = seg.start / SR
  segs.push({
    start: startSec,
    end: (seg.start + seg.samples.length) / SR,
    text: r.text.trim(),
    tokens: r.tokens || [],
    ts: r.timestamps || [],
    dur: r.durations || [],
  })
  if (segs.length % 20 === 0) {
    console.error(`seg ${segs.length} @ ${(startSec / 60).toFixed(1)}min (${((performance.now() - t0) / 1000).toFixed(0)}s)`)
  }
}
let n = 0
for (let off = 0; off < samples.length; off += 512) {
  detector.acceptWaveform(samples.subarray(off, Math.min(off + 512, samples.length)))
  while (!detector.isEmpty()) { decode(detector.front(false)); detector.pop() }
  if (++n % 2000 === 0) console.error(`vad ${(off / SR / 60).toFixed(1)}min`)
}
detector.flush()
while (!detector.isEmpty()) { decode(detector.front(false)); detector.pop() }

writeFileSync('segments.json', JSON.stringify(segs, null, 0))
const speech = segs.reduce((a, s) => a + (s.end - s.start), 0)
console.error(`done: ${segs.length} segs, speech ${(speech / 60).toFixed(1)}min, wall ${((performance.now() - t0) / 1000).toFixed(0)}s`)
