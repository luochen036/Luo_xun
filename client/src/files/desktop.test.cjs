// node --test src/files/desktop.test.cjs   (synthetic files, no Electron window)
const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs/promises')
const path = require('node:path')
const { pathToFileURL } = require('node:url')
const { createHash, randomUUID } = require('node:crypto')

test('file bridge isolates the picker, resumes only consistent parts and publishes verified bytes', async t => {
  const dir = await fs.mkdtemp(path.join(require('node:os').tmpdir(), 'luoxun-test-'))
  t.after(() => fs.rm(dir, { recursive: true, force: true }))
  const target = path.join(dir, 'test.bin')
  const bytes = Uint8Array.of(0, 255, 11, 42)
  const sha = createHash('sha256').update(bytes).digest('hex')
  const row = { id: randomUUID(), file_id: randomUUID(), name: 'test.bin', size: bytes.length, server_sha256: sha }
  const frame = { url: pathToFileURL(path.resolve(__dirname, '../../dist/index.html')).href }
  let invoke
  const moduleId = require.resolve('electron')
  require.cache[moduleId] = { loaded: true, exports: {
    app: { getPath: () => dir },
    dialog: { showSaveDialog: () => ({ filePath: target }), showOpenDialog: () => ({ filePaths: [target] }) },
    ipcMain: { handle: (_, handler) => { invoke = handler } },
  } }
  const register = require('../../electron/files.cjs')
  delete require.cache[moduleId]
  const window = { webContents: { mainFrame: frame }, once() {} }
  register(window)
  const call = (op, ...args) => invoke({ senderFrame: frame }, op, 'server|1', ...args)
  await assert.rejects(invoke({ senderFrame: { ...frame } }, 'restore', 'server|1'))
  await assert.rejects(call('save', { ...row, name: '../outside' }))
  const { key } = await call('save', row)
  await assert.rejects(call('read', key, 0, 4))
  await call('append', key, 0, bytes.slice(0, 2))
  register(window)
  assert.equal((await call('restore')).offset, 2)
  assert.equal(await invoke({ senderFrame: frame }, 'restore', 'server|2'), null)
  await fs.appendFile(path.join(dir, `.luoxun-${key}.part`), 'bad')
  assert.equal((await call('resume', key)).offset, 0)
  await call('append', key, 0, bytes.slice().reverse())
  assert.notEqual(await call('finish', key), sha)
  await assert.rejects(fs.stat(target), { code: 'ENOENT' })
  await call('append', key, 0, bytes.slice(0, 2))
  await call('append', key, 2, bytes.slice(2))
  assert.equal(await call('finish', key), sha)
  await call('remove', key)
  await assert.rejects(call('save', row))
  const source = await call('pick', 2)
  assert.equal(source.sha, sha)
  await assert.rejects(call('read', target, 0, 4))
  await assert.rejects(call('read', source.key, 2, 4))
  assert.deepEqual(await call('read', source.key, 0, 4), bytes)
  await fs.writeFile(target, bytes.slice().reverse())
  await assert.rejects(call('resume', source.key))
})
