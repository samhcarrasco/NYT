import { app, BrowserWindow } from 'electron'
import path from 'path'
import { registerHandlers } from './ipc-handlers'
import { SidecarManager } from './SidecarManager'

const isDev = !app.isPackaged
let sidecar: SidecarManager | null = null

function createWindow() {
  const win = new BrowserWindow({
    width: 1280,
    height: 800,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  })

  sidecar = new SidecarManager(win)
  sidecar.start()
    .then(() => console.log('[main] sidecar started on port', sidecar!.getPort()))
    .catch(err => console.error('[main] sidecar failed to start:', err))

  registerHandlers(win, sidecar)

  if (isDev) {
    win.loadURL('http://localhost:5173')
    win.webContents.openDevTools()
  } else {
    win.loadFile(path.join(__dirname, '../renderer/index.html'))
  }
}

app.whenReady().then(createWindow)

app.on('window-all-closed', () => {
  sidecar?.stop()
  if (process.platform !== 'darwin') app.quit()
})

app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) createWindow()
})
