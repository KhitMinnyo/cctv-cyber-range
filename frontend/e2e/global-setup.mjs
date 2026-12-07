import { randomBytes } from 'node:crypto'
import { spawn, spawnSync } from 'node:child_process'
import { mkdtemp, rm } from 'node:fs/promises'
import net from 'node:net'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')

function reservePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer()
    server.once('error', reject)
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address()
      server.close(error => error ? reject(error) : resolve(port))
    })
  })
}

function spawnLogged(command, args, options) {
  const child = spawn(command, args, { stdio: 'ignore', ...options })
  child.on('error', error => { child.spawnError = error })
  return child
}

async function stopProcess(child) {
  if (!child || child.exitCode !== null) return
  child.kill('SIGTERM')
  await new Promise(resolve => {
    const timer = setTimeout(resolve, 8000)
    child.once('exit', () => { clearTimeout(timer); resolve() })
  })
  if (child.exitCode === null) child.kill('SIGKILL')
}

async function waitForApi(url, child, timeoutMs = 60000) {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    if (child.exitCode !== null || child.spawnError) throw new Error(`API process exited during browser-test setup: ${child.spawnError ?? child.exitCode}`)
    try {
      const response = await fetch(url)
      const health = await response.json()
      if (response.ok && health.rtsp_control_api === 'available' && health.rtsp_online === 12) return
    } catch {}
    await new Promise(resolve => setTimeout(resolve, 250))
  }
  throw new Error('The native RTSP test stack did not report all 12 streams ready within 60 seconds')
}

export default async function globalSetup() {
  const mediamtx = process.env.MEDIAMTX_BIN
  if (!mediamtx) throw new Error('Set MEDIAMTX_BIN to a local MediaMTX binary before running npm run test:e2e')

  const python = path.join(ROOT, '.venv/bin/python')
  const ffmpegResult = spawnSync(python, ['-c', 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())'], { cwd: ROOT, encoding: 'utf8' })
  if (ffmpegResult.status !== 0) throw new Error('Install backend/requirements-dev.txt to provide imageio-ffmpeg for the browser integration test')

  const tempDir = await mkdtemp(path.join(os.tmpdir(), 'cctv-rtsp-e2e-'))
  const ports = {
    rtsp: await reservePort(),
    hls: await reservePort(),
    mediaApi: await reservePort(),
    api: 8000,
    control: 8090,
  }
  const master = randomBytes(32).toString('hex')
  const env = {
    ...process.env,
    RTSP_CREDENTIAL_MASTER: master,
    ENABLE_VULNERABLE_RTSP: 'false',
    CAMERA_CONFIG_DIR: path.join(ROOT, 'config'),
    MEDIAMTX_CONFIG_OUTPUT: path.join(tempDir, 'mediamtx.yml'),
    RTSP_HOST: '127.0.0.1',
    RTSP_PORT: String(ports.rtsp),
    STREAM_CONTROL_HOST: '127.0.0.1',
    STREAM_CONTROL_PORT: String(ports.control),
    RTSP_PUBLIC_BASE_URL: `rtsp://127.0.0.1:${ports.rtsp}`,
    MEDIAMTX_API_URL: `http://127.0.0.1:${ports.mediaApi}`,
    MEDIAMTX_HLS_URL: `http://127.0.0.1:${ports.hls}`,
    STREAM_CONTROL_URL: `http://127.0.0.1:${ports.control}`,
    DATABASE_URL: `sqlite:///${path.join(tempDir, 'browser-e2e.db')}`,
    ONVIF_DISCOVERY_ENABLED: 'false',
  }
  const configured = spawnSync(python, [path.join(ROOT, 'streaming/generate_config.py')], { cwd: ROOT, env, encoding: 'utf8' })
  if (configured.status !== 0) throw new Error(`MediaMTX test configuration generation failed: ${configured.stderr}`)

  const mediaEnv = {
    ...env,
    MTX_RTSPADDRESS: `127.0.0.1:${ports.rtsp}`,
    MTX_APIADDRESS: `127.0.0.1:${ports.mediaApi}`,
    MTX_HLSADDRESS: `127.0.0.1:${ports.hls}`,
  }
  const media = spawnLogged(mediamtx, [env.MEDIAMTX_CONFIG_OUTPUT], { cwd: ROOT, env: mediaEnv })
  const publisher = spawnLogged(python, [path.join(ROOT, 'streaming/publisher.py')], { cwd: ROOT, env: { ...env, FFMPEG_BIN: ffmpegResult.stdout.trim() } })
  const api = spawnLogged(python, ['-m', 'uvicorn', 'app.main:app', '--app-dir', path.join(ROOT, 'backend'), '--host', '127.0.0.1', '--port', String(ports.api)], { cwd: ROOT, env })
  process.env.CCTV_E2E_MASTER = master

  try {
    await waitForApi(`http://127.0.0.1:${ports.api}/api/health`, api)
  } catch (error) {
    await stopProcess(api)
    await stopProcess(publisher)
    await stopProcess(media)
    await rm(tempDir, { recursive: true, force: true })
    throw error
  }

  return async () => {
    await stopProcess(api)
    await stopProcess(publisher)
    await stopProcess(media)
    await rm(tempDir, { recursive: true, force: true })
    delete process.env.CCTV_E2E_MASTER
  }
}
