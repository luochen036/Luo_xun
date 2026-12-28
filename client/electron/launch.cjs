// Electron-based terminals may pass Node-only mode to child processes.
delete process.env.ELECTRON_RUN_AS_NODE
const { spawnSync } = require('node:child_process')
const result = spawnSync(require('electron'), ['.', ...process.argv.slice(2)], { stdio: 'inherit' })
if (result.error) throw result.error
process.exitCode = result.status ?? 1
