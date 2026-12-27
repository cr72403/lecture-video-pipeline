// 环境自检：node / ffmpeg / 模型 / sherpa-onnx-node。全部通过退出码 0，否则 1。
import { existsSync, statSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { availableParallelism } from 'node:os'
import { candidateModelDirs, findModelDir, loadSherpa, modelFiles, SKILL_DIR } from './lib/sensevoice.mjs'

const ok = (m) => console.log('✓ ' + m)
const bad = (m) => console.log('✗ ' + m)
let fail = 0

console.log(`平台: ${process.platform} ${process.arch} | CPU: ${availableParallelism()} 核 | platform-skill: ${SKILL_DIR}`)

// node
const major = Number(process.versions.node.split('.')[0])
if (major >= 18) ok(`node ${process.versions.node}`)
else { bad(`node ${process.versions.node}（需要 >= 18；macOS: brew install node）`); fail++ }

// ffmpeg / ffprobe
for (const bin of ['ffmpeg', 'ffprobe']) {
  try {
    const p = execFileSync('sh', ['-c', `command -v ${bin}`], { encoding: 'utf8' }).trim()
    let v = ''
    try {
      v = execFileSync(bin, ['-version'], { encoding: 'utf8' }).split('\n')[0]
    } catch {}
    ok(`${bin}: ${p}${v ? '  (' + v + ')' : ''}`)
  } catch {
    bad(`未找到 ${bin}（macOS: brew install ffmpeg；Linux: apt install ffmpeg）`)
    fail++
  }
}

// models
const mdir = findModelDir()
if (mdir) {
  const f = modelFiles(mdir)
  const size = (p) => (statSync(p).size / 1048576).toFixed(1) + 'MB'
  ok(`模型目录: ${mdir}`)
  console.log(`  model.int8.onnx ${size(f.model)} | tokens.txt ${size(f.tokens)} | silero_vad.onnx ${size(f.vad)}`)
} else {
  bad('模型缺失。运行: sh "' + SKILL_DIR + '/scripts/setup.sh"')
  console.log('  候选目录: ' + candidateModelDirs().join(' | '))
  fail++
}

// sherpa-onnx-node
try {
  const r = loadSherpa()
  ok(`sherpa-onnx-node ${r.version || '(版本未知)'}  @ ${r.pkgDir || r.from}`)
} catch (e) {
  bad('sherpa-onnx-node 未安装/不可加载。运行: sh "' + SKILL_DIR + '/scripts/setup.sh"')
  console.log('  ' + String(e.message).split('\n').join('\n  '))
  fail++
}

// 提醒
if (existsSync('/usr/bin/node')) {
  const sysMajor = execFileSync('/usr/bin/node', ['-v'], { encoding: 'utf8' }).trim()
  if (sysMajor !== 'v' + process.versions.node) {
    console.log(`提示: /usr/bin/node 是 ${sysMajor}，当前用的是 ${process.execPath}；保持当前 PATH 即可。`)
  }
}

process.exit(fail ? 1 : 0)
