const { app, BrowserWindow, Menu, Tray, nativeImage, dialog } = require('electron')
const path = require('path')
const fs = require('fs')
const net = require('net')
const { spawn, spawnSync } = require('child_process')

let mainWindow = null
let tray = null
let backendProc = null
let backendLogPath = null

const isDev = !app.isPackaged
const uiUrl = 'http://127.0.0.1:5173'
const backendHost = '127.0.0.1'
const backendPort = 8765
const repoRoot = path.join(__dirname, '..', '..', '..')
const runtimeRoot = isDev
  ? repoRoot
  : path.join(process.resourcesPath, 'clawvoice-runtime')
const assetRoot = isDev
  ? path.join(repoRoot, 'assets')
  : path.join(process.resourcesPath, 'assets')
const assetIconIco = path.join(assetRoot, 'clawvoice.ico')
const assetIconPng = path.join(assetRoot, 'clawvoice.png')
const backendScriptEntry = path.join(runtimeRoot, 'backend_launcher.py')
const backendExeEntry = path.join(runtimeRoot, 'clawvoice-local-api.exe')

if (process.platform === 'win32') {
  app.setAppUserModelId('com.clawvoice.desktop')
}
app.disableHardwareAcceleration()

function createWindow() {
  const iconPath = resolveWindowIconPath()
  mainWindow = new BrowserWindow({
    width: 1300,
    height: 820,
    minWidth: 980,
    minHeight: 620,
    backgroundColor: '#0a101f',
    title: 'ClawVoice Command Center',
    icon: iconPath || undefined,
    autoHideMenuBar: true,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
    },
  })
  if (iconPath) {
    try {
      mainWindow.setIcon(iconPath)
    } catch (_) {
      // Ignore invalid icon formats in dev.
    }
  }

  if (isDev) {
    mainWindow.loadURL(uiUrl)
  } else {
    mainWindow.loadFile(path.join(__dirname, '..', 'dist', 'index.html'))
  }
  mainWindow.webContents.on('did-fail-load', (_event, errorCode, errorDesc, validatedURL) => {
    // eslint-disable-next-line no-console
    console.error('Renderer failed to load:', { errorCode, errorDesc, validatedURL })
  })

  mainWindow.on('close', (event) => {
    if (!app.isQuiting) {
      event.preventDefault()
      mainWindow.hide()
    }
  })
}

function buildTray() {
  const trayImage = resolveTrayImage()
  if (!trayImage) {
    return
  }
  tray = new Tray(trayImage)
  tray.setToolTip('ClawVoice')

  const menu = Menu.buildFromTemplate([
    { label: 'Open Command Center', click: () => mainWindow.show() },
    { label: 'Toggle Fullscreen', click: () => mainWindow.setFullScreen(!mainWindow.isFullScreen()) },
    { type: 'separator' },
    {
      label: 'Quit',
      click: () => {
        app.isQuiting = true
        app.quit()
      },
    },
  ])

  tray.setContextMenu(menu)
  tray.on('double-click', () => mainWindow.show())
}

function resolveWindowIconPath() {
  const candidates = process.platform === 'win32'
    ? [assetIconIco, assetIconPng]
    : [assetIconPng, assetIconIco]
  for (const candidate of candidates) {
    if (!fs.existsSync(candidate)) continue
    const img = nativeImage.createFromPath(candidate)
    if (!img.isEmpty()) {
      return candidate
    }
  }
  return null
}

function resolveTrayIconPath() {
  const candidates = process.platform === 'win32'
    ? [assetIconIco, assetIconPng]
    : [assetIconPng, assetIconIco]
  for (const candidate of candidates) {
    if (!fs.existsSync(candidate)) continue
    const img = nativeImage.createFromPath(candidate)
    if (!img.isEmpty()) {
      return candidate
    }
  }
  return null
}

function resolveTrayImage() {
  const iconPath = resolveTrayIconPath()
  if (!iconPath) return null
  const icon = nativeImage.createFromPath(iconPath)
  if (icon.isEmpty()) return null
  if (process.platform === 'win32') {
    return icon.resize({ width: 20, height: 20, quality: 'best' })
  }
  return icon
}

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

function initBackendLog() {
  try {
    const logDir = path.join(app.getPath('userData'), 'logs')
    fs.mkdirSync(logDir, { recursive: true })
    backendLogPath = path.join(logDir, 'backend-startup.log')
    fs.appendFileSync(backendLogPath, `\n=== startup ${new Date().toISOString()} ===\n`)
  } catch (_) {
    backendLogPath = null
  }
}

function appendBackendLog(message) {
  try {
    if (!backendLogPath) return
    fs.appendFileSync(backendLogPath, `${new Date().toISOString()} ${message}\n`)
  } catch (_) {
    // Ignore logging errors.
  }
}

function isBackendListening(timeoutMs = 700) {
  return new Promise((resolve) => {
    const socket = new net.Socket()
    let settled = false
    const done = (ok) => {
      if (settled) return
      settled = true
      try { socket.destroy() } catch (_) {}
      resolve(ok)
    }
    socket.setTimeout(timeoutMs)
    socket.once('connect', () => done(true))
    socket.once('timeout', () => done(false))
    socket.once('error', () => done(false))
    socket.connect(backendPort, backendHost)
  })
}

async function ensureLocalBackend() {
  if (await isBackendListening()) {
    return { ok: true, detail: 'already-running' }
  }
  const candidates = []
  if (process.platform === 'win32' && fs.existsSync(backendExeEntry)) {
    candidates.push({ cmd: backendExeEntry, args: [], skipProbe: true })
  }
  if (fs.existsSync(backendScriptEntry)) {
    if (process.platform === 'win32') {
      candidates.push({ cmd: 'python', args: [backendScriptEntry] })
      candidates.push({ cmd: 'py', args: [backendScriptEntry] })
    } else {
      candidates.push({ cmd: 'python3', args: [backendScriptEntry] })
      candidates.push({ cmd: 'python', args: [backendScriptEntry] })
    }
  }
  if (candidates.length === 0) {
    // eslint-disable-next-line no-console
    console.warn('No backend entrypoint found:', { backendExeEntry, backendScriptEntry })
    return { ok: false, detail: `No backend entrypoint found (${backendExeEntry})` }
  }
  const attemptErrors = []

  for (const candidate of candidates) {
    if (!candidate.skipProbe) {
      const probe = spawnSync(candidate.cmd, ['--version'], { windowsHide: true, stdio: 'ignore' })
      if (probe.error || probe.status !== 0) {
        continue
      }
    }
    try {
      const proc = spawn(candidate.cmd, candidate.args, {
        cwd: runtimeRoot,
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'pipe'],
      })
      backendProc = proc
      let spawnFailed = false
      let spawnErrorMessage = ''
      let exitInfo = null
      proc.stdout?.on('data', (chunk) => appendBackendLog(`[stdout] ${String(chunk).trim()}`))
      proc.stderr?.on('data', (chunk) => appendBackendLog(`[stderr] ${String(chunk).trim()}`))
      proc.once('error', (err) => {
        spawnFailed = true
        spawnErrorMessage = String(err?.message || err || 'unknown spawn error')
        appendBackendLog(`[spawn-error] ${candidate.cmd} ${spawnErrorMessage}`)
      })
      proc.once('exit', (code, signal) => {
        exitInfo = `code=${code} signal=${signal || 'none'}`
        appendBackendLog(`[exit] ${candidate.cmd} ${exitInfo}`)
      })
      let ready = false
      for (let i = 0; i < 24; i += 1) {
        // up to ~12s warmup
        if (spawnFailed || proc.exitCode !== null) break
        // eslint-disable-next-line no-await-in-loop
        if (await isBackendListening()) {
          ready = true
          break
        }
        // eslint-disable-next-line no-await-in-loop
        await wait(500)
      }
      if (ready) {
        return { ok: true, detail: `started-with ${candidate.cmd}` }
      }
      attemptErrors.push(
        `${candidate.cmd} failed (${spawnErrorMessage || exitInfo || 'backend did not open port 8765'})`
      )
      stopLocalBackend()
    } catch (_) {
      // Try next python executable candidate.
    }
  }
  return { ok: false, detail: attemptErrors.join(' | ') || 'backend startup failed' }
}

function stopLocalBackend() {
  if (!backendProc || backendProc.killed) return
  try {
    if (process.platform === 'win32') {
      spawnSync('taskkill', ['/PID', String(backendProc.pid), '/T', '/F'], { windowsHide: true })
    } else {
      backendProc.kill('SIGTERM')
    }
  } catch (_) {
    // Ignore shutdown errors.
  } finally {
    backendProc = null
  }
}

app.whenReady().then(async () => {
  initBackendLog()
  createWindow()
  buildTray()
  const backend = await ensureLocalBackend()
  appendBackendLog(`[startup-result] ok=${backend.ok} detail=${backend.detail}`)
  if (!backend.ok && mainWindow && !mainWindow.isDestroyed()) {
    dialog.showMessageBox(mainWindow, {
      type: 'warning',
      title: 'Local API Not Started',
      message: 'ClawVoice could not start the local backend automatically.',
      detail: `Reason: ${backend.detail}\nLog: ${backendLogPath || 'not available'}\n\nInstall Python 3.11+ and required dependencies, or connect to a remote OpenClaw host in Setup Wizard.`,
      buttons: ['OK'],
    }).catch(() => {})
  }

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow()
    } else {
      mainWindow.show()
    }
  })
}).catch((err) => {
  // Prevent silent exits from unhandled promise rejection on startup.
  // eslint-disable-next-line no-console
  console.error('Failed to initialize Electron app:', err)
  app.exit(1)
})

app.on('before-quit', () => {
  app.isQuiting = true
  stopLocalBackend()
})

app.on('window-all-closed', () => {
  // Keep running in tray on Windows.
})
