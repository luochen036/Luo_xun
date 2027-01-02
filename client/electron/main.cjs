const { app, BrowserWindow, safeStorage, ipcMain } = require('electron')
const path = require('node:path')
const { pathToFileURL } = require('node:url')
const fs = require('node:fs/promises')

const smoke = process.argv.includes('--smoke')
let window

async function openWindow() {
  window = new BrowserWindow({
    show: !smoke,
    width: 1220, height: 810, autoHideMenuBar: true,
    webPreferences: { preload: path.join(__dirname, 'preload.cjs'), sandbox: true, contextIsolation: true, nodeIntegration: false },
  })
  window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  window.webContents.on('will-navigate', event => event.preventDefault())
  const page = path.join(__dirname, '../dist/index.html')
  require('./files.cjs')(window)
  ipcMain.handle('lx-session', async (event, origin, value) => {
    const frame = event.senderFrame
    if (!frame || frame !== window.webContents.mainFrame || frame.url.split('#')[0] !== pathToFileURL(page).href) throw Error('来源无效')
    const file = path.join(app.getPath('userData'), 'lx-session.bin')
    if (value === null) return fs.rm(file,{force:true})
    if (!safeStorage.isEncryptionAvailable()) return
    if (value === undefined) {
      try {
        const saved = JSON.parse(safeStorage.decryptString(await fs.readFile(file)))
        if (saved.origin === origin) return saved.refresh
      } catch { return }
    } else if (typeof value === 'string' && value.length < 256) {
      await fs.writeFile(file, safeStorage.encryptString(JSON.stringify({origin,refresh:value})))
    }
  })
  await window.loadFile(page)
  if (smoke) {
    const ready = await window.webContents.executeJavaScript(`Boolean(
      window.localFiles && window.lxSession &&
      document.querySelector('#app .gate .signin .enter, #app .workspace .rail-tab') &&
      ['tide', 'shore'].includes(document.documentElement.dataset.theme) &&
      getComputedStyle(document.documentElement).getPropertyValue('--bg').trim()
    )`)
    if (!ready) throw new Error('Desktop workspace or theme bootstrap did not mount')
    console.log('Electron + Vue + theme bootstrap OK')
    app.quit()
  }
}

app.whenReady().then(openWindow).catch(error => {
  console.error(error)
  app.exit(1)
})
app.on('window-all-closed', () => app.quit())
