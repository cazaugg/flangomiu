#!/usr/bin/env node
// Flangomiu local dev orchestrator — starts Flask + Vite together and picks
// free ports, so the two processes never clash with something already running.
//
//   npm run dev                    # API + web
//   npm run dev -- --api           # only the Flask API
//   npm run dev -- --web           # only the Vite dev server
//
// Options:
//   --api-port N      preferred Flask port        (default 5000, auto-shifts)
//   --web-port N      preferred Vite port         (default 5173, auto-shifts)
//   --strict-port     fail instead of shifting when the preferred port is taken
//   --no-install      do not install missing dependencies
//   --help, -h        show this help

import { spawn, spawnSync } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { createServer } from 'node:net'
import path from 'node:path'
import process from 'node:process'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const BACKEND = path.join(ROOT, 'backend')
const FRONTEND = path.join(ROOT, 'frontend')
const IS_WIN = process.platform === 'win32'
// silence the shell+args deprecation warning we intentionally trigger on Windows
process.noDeprecation = true
const NPM = IS_WIN ? 'npm.cmd' : 'npm'
const DEFAULT_API_PORT = 5000
const DEFAULT_WEB_PORT = 5173
const SCAN_SIZE = 100

// ---------------------------------------------------------------------------
// tiny terminal helpers
// ---------------------------------------------------------------------------
const tty = process.stdout.isTTY && !process.env.NO_COLOR
const paint = (code) => (s) => (tty ? `\x1b[${code}m${s}\x1b[0m` : s)
const bold = paint('1')
const dim = paint('2')
const red = paint('31')
const green = paint('32')
const yellow = paint('33')
const cyan = paint('36')
const apiTag = cyan('[api]  ')
const webTag = green('[web]  ')
const setupTag = yellow('[setup]')

function fail(message) {
  process.stderr.write(`${red('error')} ${message}\n`)
  process.exit(1)
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

// ---------------------------------------------------------------------------
// argument parsing
// ---------------------------------------------------------------------------
const flags = new Set()
let apiPortFlag = null
let webPortFlag = null
const rawArgs = process.argv.slice(2)

function positivePort(value, label) {
  const port = Number(value)
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    fail(`${label} needs a port number between 1 and 65535`)
  }
  return port
}

for (let i = 0; i < rawArgs.length; i++) {
  const arg = rawArgs[i]
  if (arg === '--api-port') apiPortFlag = positivePort(rawArgs[++i], '--api-port')
  else if (arg === '--web-port') webPortFlag = positivePort(rawArgs[++i], '--web-port')
  else if (arg.startsWith('-')) flags.add(arg)
  else fail(`unknown argument: ${arg}`)
}
const has = (flag) => flags.has(flag)

if (has('--help') || has('-h')) {
  const source = readFileSync(fileURLToPath(import.meta.url), 'utf8').split('\n')
  const end = source.findIndex((line) => line.startsWith('import '))
  process.stdout.write(source.slice(0, end > 0 ? end : source.length).join('\n') + '\n')
  process.exit(0)
}

if (has('--api') && has('--web')) fail('use either --api or --web, not both')

// ---------------------------------------------------------------------------
// prerequisites
// ---------------------------------------------------------------------------
function checkNode() {
  const [major, minor] = process.versions.node.split('.').map(Number)
  if (major < 18 || (major === 18 && minor < 18)) {
    fail(`Node >= 18.18 required (found ${process.versions.node})`)
  }
}

function commandExists(cmd) {
  const probe = IS_WIN ? 'where' : 'which'
  return spawnSync(probe, [cmd], { stdio: 'ignore' }).status === 0
}

function runSync(cmd, args, options = {}) {
  return spawnSync(cmd, args, { stdio: 'inherit', ...options })
}

function envPort(name) {
  const value = process.env[name]
  return value ? positivePort(value, name) : null
}

// ---------------------------------------------------------------------------
// ports
// ---------------------------------------------------------------------------
function probeHost(port, host) {
  return new Promise((resolve, reject) => {
    const server = createServer()
    server.once('error', reject)
    server.once('listening', () => {
      server.close(() => resolve())
    })
    server.listen(port, host)
  })
}

const PROBE_HOSTS = ['127.0.0.1', '::1', '0.0.0.0', '::']

/** A port is free only if it can be bound on every local interface — some
 *  apps listen on IPv6/`localhost` and are invisible to a 127.0.0.1-only check. */
async function portFree(port) {
  for (const host of PROBE_HOSTS) {
    try {
      await probeHost(port, host)
    } catch (err) {
      if (err.code === 'EAFNOSUPPORT' || err.code === 'EADDRNOTAVAIL' || err.code === 'ENOTFOUND') {
        continue
      }
      if (err.code === 'EADDRINUSE' || err.code === 'EACCES') return false
      throw err
    }
  }
  return true
}

async function findFreePort(preferred, label) {
  for (let port = preferred; port < preferred + SCAN_SIZE; port++) {
    if (await portFree(port)) return port
    if (has('--strict-port')) {
      const hint = IS_WIN
        ? `netstat -ano | findstr :${port}`
        : `lsof -nP -iTCP:${port} -sTCP:LISTEN`
      fail(`${label} port ${port} is in use (strict mode). Find it with: ${hint}`)
    }
  }
  fail(`no free ${label} port near ${preferred}`)
}

// ---------------------------------------------------------------------------
// bootstrap
// ---------------------------------------------------------------------------
async function ensureBackend() {
  if (!commandExists('uv')) {
    fail('uv not found. Install it (https://docs.astral.sh/uv) or run `uv sync` in backend/ manually.')
  }
  if (existsSync(path.join(BACKEND, '.venv'))) return
  if (has('--no-install')) fail('backend venv missing and --no-install is set; run: cd backend && uv sync')
  process.stdout.write(`${setupTag} creating backend/.venv and installing deps (uv sync)\n`)
  if (runSync('uv', ['sync'], { cwd: BACKEND }).status !== 0) fail('uv sync failed')
}

async function ensureFrontend() {
  if (existsSync(path.join(FRONTEND, 'node_modules'))) return
  if (has('--no-install')) fail('frontend deps missing and --no-install is set; run: npm --prefix frontend install')
  if (!commandExists('npm')) fail('npm not found (Node >= 18.18 required)')
  const useCi = existsSync(path.join(FRONTEND, 'package-lock.json'))
  process.stdout.write(`${setupTag} installing frontend deps (npm ${useCi ? 'ci' : 'install'})\n`)
  const install = runSync(NPM, [useCi ? 'ci' : 'install'], { cwd: FRONTEND, shell: IS_WIN })
  if (install.status !== 0) fail('frontend dependency install failed')
}

// ---------------------------------------------------------------------------
// process plumbing
// ---------------------------------------------------------------------------
let backend = null
let frontend = null
let shuttingDown = false

function stream(child, tag) {
  const pipe = (source, sink) => {
    if (!source) return
    let buffer = ''
    source.setEncoding('utf8')
    source.on('data', (chunk) => {
      buffer += chunk
      const lines = buffer.split(/\r?\n/)
      buffer = lines.pop() ?? ''
      for (const line of lines) sink.write(`${tag} ${line}\n`)
    })
    source.on('end', () => {
      if (buffer) sink.write(`${tag} ${buffer}\n`)
    })
  }
  pipe(child.stdout, process.stdout)
  pipe(child.stderr, process.stderr)
}

/** Echo Vite's actual URL once it announces it — the dev server's chosen port
 *  is authoritative, so we never have to guess (or lie) about it. */
function watchReady(child, preferredPort) {
  let buffer = ''
  let announced = false
  child.stdout.on('data', (chunk) => {
    if (announced) return
    buffer = (buffer + chunk.toString()).slice(-2000)
    // Vite colourises the URL, so strip ANSI (possibly split across chunks)
    const clean = buffer.replace(/\x1b\[[0-9;]*m/g, '')
    const match = clean.match(/https?:\/\/(?:localhost|127\.0\.0\.1):(\d+)/i)
    if (!match) return
    announced = true
    const webPort = Number(match[1])
    const note = webPort !== preferredPort ? dim(` (${preferredPort} was taken)`) : ''
    process.stdout.write(`${webTag} ${green('ready')}  ->  http://localhost:${webPort}${note}\n`)
  })
}

/** Poll the health endpoint so the API URL is only advertised once it works. */
async function waitForApi(port) {
  const url = `http://127.0.0.1:${port}/api/health`
  const deadline = Date.now() + 30_000
  while (!shuttingDown && Date.now() < deadline) {
    try {
      const res = await fetch(url, { signal: AbortSignal.timeout(800) })
      if (res.ok) {
        process.stdout.write(`${apiTag} ${green('ready')}  ->  http://127.0.0.1:${port}\n`)
        return
      }
    } catch {
      /* not up yet */
    }
    await sleep(250)
  }
  if (!shuttingDown) {
    process.stderr.write(`${apiTag} ${yellow('warn')} /api/health did not answer within 30s\n`)
  }
}

function killTree(child) {
  if (!child || child.exitCode !== null || child.signalCode !== null) return
  killTreePid(child.pid)
}

function killTreePid(pid) {
  if (!pid) return false
  if (IS_WIN) {
    return spawnSync('taskkill', ['/pid', String(pid), '/T', '/F'], { stdio: 'ignore' }).status === 0
  }
  try {
    process.kill(-pid, 'SIGTERM')
    return true
  } catch {
    try {
      process.kill(pid, 'SIGTERM')
      return true
    } catch {
      return false
    }
  }
}

function shutdown(code = 0) {
  if (shuttingDown) return
  shuttingDown = true
  killTree(backend)
  killTree(frontend)
  process.exitCode = code
  setTimeout(() => process.exit(code), 300)
}

function supervise(child, tag) {
  child.on('error', (err) => {
    process.stderr.write(`${tag} ${red(err.message)}\n`)
    shutdown(1)
  })
  child.on('exit', (code, signal) => {
    if (shuttingDown) return
    process.stdout.write(`${tag} stopped (${code ?? signal})\n`)
    shutdown(code ?? 1)
  })
}

process.on('SIGINT', () => {
  process.stdout.write('\n')
  shutdown(0)
})
process.on('SIGTERM', () => shutdown(0))

// ---------------------------------------------------------------------------
// dev
// ---------------------------------------------------------------------------

/** Read IMMICH_* settings from the root .env into the dev processes.
 *  Only the Immich keys are loaded: the same .env also holds deployment
 *  settings (e.g. DATA_DIR=/data/flagomiu) that must not leak into local dev.
 *  Real environment variables win over the file. */
function loadDevEnv() {
  const file = path.join(ROOT, '.env')
  if (!existsSync(file)) return
  for (const rawLine of readFileSync(file, 'utf8').split(/\r?\n/)) {
    const line = rawLine.trim()
    if (!line || line.startsWith('#')) continue
    const match = line.match(/^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$/)
    if (!match) continue
    const [, key, rawValue] = match
    if (!key.startsWith('IMMICH_')) continue
    let value = rawValue.trim()
    if (
      value.length >= 2 &&
      ((value.startsWith('"') && value.endsWith('"')) ||
        (value.startsWith("'") && value.endsWith("'")))
    ) {
      value = value.slice(1, -1)
    }
    if (value && process.env[key] === undefined) process.env[key] = value
  }
}

async function cmdDev() {
  checkNode()
  loadDevEnv()

  const onlyApi = has('--api')
  const onlyWeb = has('--web')
  const needApi = onlyApi || (!onlyApi && !onlyWeb)
  const needWeb = onlyWeb || (!onlyApi && !onlyWeb)

  if (!has('--no-install')) {
    if (needApi) await ensureBackend()
    if (needWeb) await ensureFrontend()
  }

  const preferredApi = apiPortFlag ?? envPort('FLANGOMIU_API_PORT') ?? DEFAULT_API_PORT
  const preferredWeb = webPortFlag ?? envPort('FLANGOMIU_WEB_PORT') ?? DEFAULT_WEB_PORT

  const apiPort = needApi ? await findFreePort(preferredApi, 'API') : preferredApi
  let webPort = needWeb ? await findFreePort(preferredWeb, 'Web') : preferredWeb
  if (needApi && needWeb && webPort === apiPort) {
    webPort = await findFreePort(webPort + 1, 'Web')
  }

  const apiNote = needApi && apiPort !== preferredApi ? dim(` (${preferredApi} busy)`) : ''
  const webNote = needWeb && webPort !== preferredWeb ? dim(` (${preferredWeb} busy)`) : ''
  const webLine = !needWeb
    ? '  Web  (not started)'
    : `  Web  http://localhost:${webPort}${webNote}   <- open this`

  process.stdout.write(
    [
      '',
      bold('Flangomiu dev'),
      needApi ? `  API  http://127.0.0.1:${apiPort}${apiNote}` : '  API  (not started)',
      webLine,
      dim('  Ctrl+C stops both.'),
      '',
    ].join('\n') + '\n',
  )

  if (needApi) {
    backend = spawn('uv', ['run', 'python', 'run.py'], {
      cwd: BACKEND,
      env: {
        ...process.env,
        FLANGOMIU_API_PORT: String(apiPort),
        PORT: String(apiPort),
        FLASK_DEBUG: process.env.FLASK_DEBUG ?? '1',
        PYTHONUNBUFFERED: '1',
      },
      stdio: ['ignore', 'pipe', 'pipe'],
      detached: !IS_WIN,
    })
    stream(backend, apiTag)
    supervise(backend, apiTag)
    waitForApi(apiPort)
  }

  if (needWeb) {
    frontend = spawn(NPM, ['run', 'dev', '--', '--port', String(webPort)], {
      cwd: FRONTEND,
      env: {
        ...process.env,
        FLANGOMIU_API_PORT: String(apiPort),
        FLANGOMIU_API_URL: `http://127.0.0.1:${apiPort}`,
        FLANGOMIU_WEB_PORT: String(webPort),
      },
      stdio: ['ignore', 'pipe', 'pipe'],
      shell: IS_WIN,
      detached: !IS_WIN,
    })
    stream(frontend, webTag)
    watchReady(frontend, webPort)
    supervise(frontend, webTag)
  }
}

cmdDev().catch((err) => fail(err?.message ?? String(err)))
