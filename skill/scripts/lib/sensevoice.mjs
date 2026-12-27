// 共享的依赖/模型定位逻辑（跨 macOS / Linux）
import { createRequire } from 'node:module'
import { existsSync, readFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

export const LIB_DIR = dirname(fileURLToPath(import.meta.url))
export const SKILL_DIR = resolve(LIB_DIR, '..', '..')
export const HOME = homedir()

/** 候选模型目录（按优先级） */
export function candidateModelDirs() {
  const dirs = []
  if (process.env.SENSEVOICE_MODEL_DIR) dirs.push(process.env.SENSEVOICE_MODEL_DIR)
  dirs.push(join(SKILL_DIR, 'models'))
  // 旧版硬编码位置，兼容已有安装
  dirs.push(join(HOME, '.dsh', 'speech-to-text', 'sensevoice', 'models'))
  dirs.push(join(HOME, '.dsh-web', 'speech-to-text', 'sensevoice', 'models'))
  return dirs
}

export function modelFiles(base) {
  return {
    model: join(base, 'sensevoice-onnx', 'model.int8.onnx'),
    tokens: join(base, 'sensevoice-onnx', 'tokens.txt'),
    vad: join(base, 'silero', 'silero_vad.onnx'),
  }
}

export function modelDirComplete(dir) {
  const f = modelFiles(dir)
  return existsSync(f.model) && existsSync(f.tokens) && existsSync(f.vad)
}

/** 找到可用的模型目录；找不到返回 null */
export function findModelDir() {
  for (const d of candidateModelDirs()) if (modelDirComplete(d)) return d
  return null
}

export function requireModelDir() {
  const dir = findModelDir()
  if (dir) return dir
  throw new Error(
    `找不到 SenseVoice 模型。请在 skill 目录运行: sh "${join(SKILL_DIR, 'scripts', 'setup.sh')}"\n` +
    `或设置 SENSEVOICE_MODEL_DIR 指向包含 sensevoice-onnx/ 与 silero/ 的目录。\n候选位置: ${candidateModelDirs().join(' | ')}`
  )
}

/** 找到并加载 sherpa-onnx-node（优先 skill 内 node_modules，其次 cwd、DSH 自带、全局） */
export function loadSherpa() {
  const candidates = []
  if (process.env.SHERPA_REQUIRE_FROM) candidates.push(process.env.SHERPA_REQUIRE_FROM)
  candidates.push(join(SKILL_DIR, 'package.json'))
  candidates.push(join(process.cwd(), 'package.json'))
  // DSH 自带（Linux 安装布局；macOS 若 DSH 内置了 sherpa 也可被以下路径命中）
  candidates.push(join(HOME, '.local', 'node24', 'lib', 'node_modules', '@deepseek-ai', 'dsh',
    'node_modules', '@deepseek-ai', 'dsh-experimental-speech-to-text-sensevoice', 'package.json'))
  // 常见全局 node_modules
  for (const root of ['/opt/homebrew/lib/node_modules', '/usr/local/lib/node_modules',
    join(HOME, '.npm-global', 'lib', 'node_modules')]) {
    candidates.push(join(root, '_dsh_resolve_', 'noop.js'))
  }
  const errors = []
  for (const from of candidates) {
    try {
      const req = createRequire(from)
      const sherpa = req('sherpa-onnx-node')
      let version = ''
      let pkgDir = ''
      try {
        pkgDir = dirname(req.resolve('sherpa-onnx-node/package.json'))
        version = JSON.parse(readFileSync(join(pkgDir, 'package.json'), 'utf8')).version
      } catch {}
      return { sherpa, from, version, pkgDir }
    } catch (e) {
      errors.push(`${from}: ${e.code || e.message}`)
    }
  }
  throw new Error(
    `找不到 sherpa-onnx-node。请在 skill 目录运行: sh "${join(SKILL_DIR, 'scripts', 'setup.sh')}"\n` +
    `尝试过的解析位置:\n  ${errors.join('\n  ')}`
  )
}
