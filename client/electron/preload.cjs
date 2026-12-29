const { contextBridge, ipcRenderer } = require('electron')

if (process.isMainFrame && location.protocol === 'file:') {
  const files = {}
  for (const op of ['restore', 'pick', 'pickFolder', 'save', 'resume', 'read', 'append', 'finish', 'reset', 'checkpoint', 'remove']) {
    files[op] = (...args) => ipcRenderer.invoke('luoxun:files', op, ...args)
  }
  contextBridge.exposeInMainWorld('localFiles', files)
  contextBridge.exposeInMainWorld('lxSession', (origin, value) => ipcRenderer.invoke('lx-session', origin, value))
}
