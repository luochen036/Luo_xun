// Build a portable Windows client from the installed Electron distribution.
const fs = require('node:fs')
const path = require('node:path')
const { spawnSync } = require('node:child_process')
const client = path.resolve(__dirname, '../client')
const electron = require(path.join(client, 'node_modules/electron'))
const root = path.join(client, 'dist-portable')
const output = path.join(root, 'LuoXun-' + Date.now())
if (process.platform !== 'win32') throw Error('Run on Windows')
const target = path.join(output, 'resources/app')
fs.cpSync(path.dirname(electron), output, { recursive: true, filter: p => path.basename(p) !== 'default_app.asar' })
fs.mkdirSync(path.join(target, 'electron'), { recursive: true })
for (const name of ['main.cjs', 'files.cjs', 'folder.cjs', 'preload.cjs']) {
  fs.copyFileSync(path.join(client, 'electron',name), path.join(target,'electron',name))
}
fs.copyFileSync(path.join(client,'package.json'), path.join(target,'package.json'))
fs.cpSync(path.join(client,'dist'), path.join(target,'dist'), {recursive:true})
const exe = path.join(output,'LuoXun.exe')
fs.renameSync(path.join(output,'electron.exe'),exe)
delete process.env.ELECTRON_RUN_AS_NODE
const result = spawnSync(exe,['--smoke'],{stdio:'inherit',timeout:30000})
if (result.status !== 0) throw result.error || Error('Portable smoke check failed')
// Keep one distributable: remove older builds only after the new one passes smoke.
for (const name of fs.readdirSync(root)) {
  const old = path.join(root, name)
  if (name.startsWith('LuoXun-') && old !== output) {
    fs.rmSync(old, { recursive: true, force: true, maxRetries: 3, retryDelay: 200 })
  }
}
console.log(exe)
