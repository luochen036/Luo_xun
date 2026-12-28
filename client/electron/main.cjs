const { app, BrowserWindow } = require('electron')
const path = require('node:path')

const smoke = process.argv.includes('--smoke')
let window

async function openWindow() {
  window = new BrowserWindow({
    show: !smoke,
    webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false },
  })
  window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  window.webContents.on('will-navigate', event => event.preventDefault())
  await window.loadFile(path.join(__dirname, '../dist/index.html'))
  if (smoke) {
    const title = await window.webContents.executeJavaScript("document.querySelector('#app h1')?.textContent")
    if (title !== '洛讯') throw new Error('Vue did not mount')
    console.log('Electron + Vue OK')
    app.quit()
  }
}

app.whenReady().then(openWindow).catch(error => {
  console.error(error)
  app.exit(1)
})
app.on('window-all-closed', () => app.quit())
