const { app, dialog, ipcMain } = require('electron')
const fs = require('node:fs/promises')
const path = require('node:path')
const { pathToFileURL } = require('node:url')
const { createHash, randomUUID } = require('node:crypto')

const limit = 512 * 1024 ** 2
const uuid = value => typeof value === 'string' && /^[a-f\d-]{36}$/i.test(value)
const bytes = (n, max = limit) => Number.isSafeInteger(n) && n >= 0 && n <= max
function check(ok, text = '文件任务参数无效') {
  if (!ok) throw new Error(text)
}
async function hash(file, size) {
  const handle = await fs.open(file, 'r')
  try {
    const stat = await handle.stat()
    check(stat.isFile() && stat.size === size, '本地文件大小已变化')
    const digest = createHash('sha256')
    for await (const chunk of handle.createReadStream({ autoClose: false })) digest.update(chunk)
    return digest.digest('hex')
  } finally { await handle.close() }
}

module.exports = function register(window) {
  const root = app.getPath('userData')
  const page = pathToFileURL(path.join(__dirname, '../dist/index.html')).href
  // One outstanding task per account and origin. No renderer-supplied paths.
  let busy = false
  ipcMain.handle('luoxun:files', async (event, op, scope, key, ...args) => {
    const frame = event.senderFrame
    check(frame && frame === window.webContents.mainFrame && frame.url.split('#')[0] === page)
    check(typeof scope === 'string' && scope.length > 0 && scope.length < 2048)
    check(!busy, '本地文件正忙，请稍后重试')
    busy = true
    const meta = path.join(root, `transfer-${createHash('sha256').update(scope).digest('hex')}.json`)
    try {
      let task
      try { task = JSON.parse(await fs.readFile(meta, 'utf8')) }
      catch (err) { if (err.code !== 'ENOENT') throw err }
      const persist = async () => {
        await fs.writeFile(meta + '.tmp', JSON.stringify(task), { mode: 0o600 })
        await fs.rename(meta + '.tmp', meta)
      }
      const summary = () => {
        if (!task) return null
        const { file, ...result } = task
        return result
      }
      if (op === 'restore') return summary()
      if (op === 'pick' || op === 'save') {
        check(!task, '请先继续或移除上次任务')
        const id = randomUUID()
        if (op === 'pick') {
          check(Number.isSafeInteger(key) && key > 0)
          const { canceled, filePaths } = await dialog.showOpenDialog(window, { properties: ['openFile'] })
          if (canceled) return null
          const file = filePaths[0]
          const { size } = await fs.lstat(file)
          check(bytes(size), '桌面端单个文件不能超过 512 MiB')
          task = { key: id, file, name: path.basename(file), size, recipient: key, offset: 0, sha: await hash(file, size) }
        } else {
          const { id: transfer, file_id: object, name, size, server_sha256: sha } = key
          check(uuid(transfer) && uuid(object) && bytes(size) && typeof sha === 'string' && /^[a-f\d]{64}$/.test(sha))
          check(typeof name === 'string' && name.length <= 255 && !/[\\/:*?"<>|\x00-\x1f]/.test(name) && !/^\.+$/.test(name))
          const result = await dialog.showSaveDialog(window, { defaultPath: name, title: '保存到新文件' })
          if (result.canceled) return null
          const file = result.filePath
          check(!(await fs.lstat(file).catch(err => { if (err.code !== 'ENOENT') throw err })), '为避免覆盖，请另选新文件名')
          task = { key: id, file, transfer, object, name, size, sha, offset: 0 }
        }
        await persist()
        return summary()
      }
      check(task && key === task.key, '任务已变更，请刷新')
      const part = path.join(path.dirname(task.file), `.luoxun-${task.key}.part`)
      const clearPart = async () => {
        await fs.rm(part, { force: true })
        task.offset = 0
        await persist()
      }
      if (op === 'remove') {
        if (task.transfer) await fs.rm(part, { force: true })
        await fs.unlink(meta)
        return
      }
      if (op === 'checkpoint') {
        const [action, upload, offset, chunk, index] = args
        check(['start','request','ack','interrupt','verified','sent','mismatch'].includes(action))
        check(bytes(offset, task.size) && bytes(chunk) && bytes(index) && (!upload || uuid(upload)))
        if (!task.transfer) {
          check(!task.upload || task.upload === upload)
          task.upload = upload || undefined
          task.offset = offset
        }
        const time = new Date().toISOString()
        if (action === 'interrupt') task.disconnected = time
        if (action === 'start') delete task.disconnected
        await persist()
        const record = { time, action, upload: task.upload, transfer: task.transfer, size: task.size, offset, chunk, index }
        await fs.appendFile(path.join(root, 'transfer-events.jsonl'), JSON.stringify(record) + '\n')
        return
      }
      if (op === 'resume') {
        if (!task.transfer || task.saved) {
          check(await hash(task.file, task.size) === task.sha, '文件内容已变化，不能继续原任务')
        } else {
          const stat = await fs.lstat(part).catch(err => { if (err.code !== 'ENOENT') throw err })
          if (!task.offset || !stat?.isFile() || stat.size !== task.offset || stat.nlink !== 1) await clearPart()
        }
        return summary()
      }
      const [offset, data] = args
      if (op === 'read') {
        check(!task.transfer && bytes(offset) && bytes(data, 8 * 1024 ** 2) && offset + data <= task.size)
        const file = await fs.open(task.file, 'r')
        try {
          const block = new Uint8Array(data)
          const result = await file.read(block, 0, data, offset)
          check(result.bytesRead === data, '源文件读取不完整')
          return block
        } finally { await file.close() }
      }
      check(task.transfer && !task.saved)
      if (op === 'reset') return clearPart()
      if (op === 'append') {
        check(task.offset === offset && data instanceof Uint8Array && bytes(data.length, 8 * 1024 ** 2) && offset + data.length <= task.size)
        if (offset) check((await fs.lstat(part)).isFile())
        const file = await fs.open(part, offset ? 'a' : 'wx', 0o600)
        try {
          const stat = await file.stat()
          check(stat.nlink === 1 && stat.size === offset, '临时文件已变化，请重新继续')
          await file.writeFile(data)
          await file.sync()
        } finally { await file.close() }
        task.offset += data.length
        await persist()
        return
      }
      check(op === 'finish' && task.offset === task.size)
      const digest = await hash(part, task.size)
      if (digest !== task.sha) await clearPart()
      else {
        // Publish without overwriting a file created since the save dialog.
        await fs.link(part, task.file)
        await fs.unlink(part)
        task.saved = true
        await persist()
      }
      return digest
    } catch (err) {
      // Node filesystem exceptions include absolute paths. Keep them out of IPC.
      if (err.code) throw new Error(`本地文件操作失败 (${err.code})`)
      throw err
    } finally { busy = false }
  })
  window.once('closed', () => ipcMain.removeHandler('luoxun:files'))
}
