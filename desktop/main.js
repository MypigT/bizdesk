const { app, BrowserWindow, shell, dialog } = require('electron')
const { spawn } = require('child_process')
const path = require('path')
const http = require('http')
const net = require('net')

const isDev = !app.isPackaged
const PORT = 8010
let backend = null
let win = null

/** 找空闲端口：8010 被占就顺延 */
function findPort(start) {
  return new Promise((resolve) => {
    const tryPort = (p) => {
      const srv = net.createServer()
      srv.once('error', () => (p < start + 20 ? tryPort(p + 1) : resolve(start)))
      srv.once('listening', () => srv.close(() => resolve(p)))
      srv.listen(p, '127.0.0.1')
    }
    tryPort(start)
  })
}

function waitHealthy(port, tries = 120) {
  return new Promise((resolve, reject) => {
    const tick = (n) => {
      const req = http.get(`http://127.0.0.1:${port}/api/health`, (res) => {
        res.resume()
        res.statusCode === 200 ? resolve() : retry(n)
      })
      req.on('error', () => retry(n))
      req.setTimeout(1500, () => req.destroy())
    }
    const retry = (n) => (n <= 0 ? reject(new Error('后端启动超时')) : setTimeout(() => tick(n - 1), 500))
    tick(tries)
  })
}

function backendCommand(port) {
  if (isDev) {
    const py = path.join(__dirname, '..', 'server', '.venv', 'Scripts', 'python.exe')
    return { cmd: py, args: ['-m', 'uvicorn', 'app.main:app', '--port', String(port)], cwd: path.join(__dirname, '..', 'server') }
  }
  const exe = path.join(process.resourcesPath, 'backend', 'bizdesk-server.exe')
  return { cmd: exe, args: ['--port', String(port)], cwd: path.dirname(exe) }
}

async function startBackend() {
  const port = await findPort(PORT)
  const { cmd, args, cwd } = backendCommand(port)
  backend = spawn(cmd, args, { cwd, windowsHide: true, stdio: 'ignore' })
  backend.on('error', (e) => dialog.showErrorBox('后端启动失败', e.message))
  await waitHealthy(port)
  return port
}

function createWindow(port) {
  win = new BrowserWindow({
    width: 1360,
    height: 860,
    minWidth: 1080,
    minHeight: 680,
    title: '商贸工作台',
    backgroundColor: '#f4f6fa',
    autoHideMenuBar: true,
    webPreferences: { contextIsolation: true, nodeIntegration: false }
  })
  win.loadURL(`http://127.0.0.1:${port}/`)
  win.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url)
    return { action: 'deny' }
  })
}

app.whenReady().then(async () => {
  try {
    const port = await startBackend()
    createWindow(port)
  } catch (e) {
    dialog.showErrorBox('启动失败', String(e.message || e))
    app.quit()
  }
})

app.on('window-all-closed', () => app.quit())
app.on('before-quit', () => {
  if (backend && !backend.killed) backend.kill()
})
