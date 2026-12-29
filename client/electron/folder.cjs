// LX folder v1: raw file bytes in traversal order, UTF-8 manifest, uint32 LE manifest length, magic.
const native = process.versions.electron ? require('original-fs') : require('node:fs')
const { promises: fs, createReadStream, createWriteStream } = native
const path = require('node:path')
const { createHash } = require('node:crypto')
const { pipeline } = require('node:stream/promises')
const limit = 512 * 1024 ** 2
const maxManifest = 4 * 1024 ** 2
const magic = Buffer.from('LXF1')

function valid(ok) {
  if (!ok) throw Error('文件夹清单、路径或文件内容异常，未完成传输')
}
function checkName(name) {
  valid(typeof name === 'string' && name.length > 0 && name.length <= 255 && name.isWellFormed() &&
    !/[\\/:*?"<>|\x00-\x1f]|[. ]$/.test(name) && !/^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³]) *(\.|$)/i.test(name))
}
async function hash(file, size) {
  const stat = await fs.lstat(file)
  valid(stat.isFile() && stat.size === size)
  const digest = createHash('sha256')
  for await (const chunk of createReadStream(file)) digest.update(chunk)
  return digest.digest('hex')
}

async function pack(root, output) {
  checkName(path.basename(root))
  valid(path.relative(root, output).startsWith('..' + path.sep) || path.isAbsolute(path.relative(root, output)))
  const entries = []
  let offset = 0
  const handle = await fs.open(output, 'wx', 0o600)
  async function walk(dir, prefix) {
    valid((await fs.lstat(dir)).isDirectory())
    for (const name of await fs.readdir(dir)) {
      checkName(name)
      const relative = prefix + name
      valid(entries.length < 10000 && relative.length <= 1024 && relative.split('/').length <= 64)
      const file = path.join(dir, name)
      const stat = await fs.lstat(file)
      if (stat.isDirectory()) {
        entries.push({ path: relative, size: null })
        await walk(file, relative + '/')
      } else {
        if (!stat.isFile()) throw Error('文件夹不支持链接或特殊文件')
        if (offset + stat.size > limit) throw Error('文件夹封装后不能超过 512 MiB')
        const digest = createHash('sha256')
        const start = offset
        for await (const chunk of createReadStream(file)) {
          offset += chunk.length
          valid(offset - start <= stat.size)
          digest.update(chunk)
          await handle.writeFile(chunk)
        }
        valid(offset - start === stat.size)
        entries.push({ path: relative, size: stat.size, sha256: digest.digest('hex') })
      }
    }
  }
  let complete = false
  try {
    await walk(root, '')
    const manifest = Buffer.from(JSON.stringify(entries))
    if (manifest.length > maxManifest || offset + manifest.length + 8 > limit) throw Error('文件夹清单超过 4 MiB 或封装后超过 512 MiB')
    const footer = Buffer.alloc(8)
    footer.writeUInt32LE(manifest.length)
    magic.copy(footer, 4)
    await handle.writeFile(manifest)
    await handle.writeFile(footer)
    await handle.sync()
    complete = true
    return offset + manifest.length + 8
  } finally {
    await handle.close()
    if (!complete) await fs.unlink(output)
  }
}

async function manifestOf(file, size) {
  valid(size >= 8 && size <= limit)
  const handle = await fs.open(file, 'r')
  try {
    const footer = Buffer.alloc(8)
    valid((await handle.read(footer, 0, 8, size - 8)).bytesRead === 8 && footer.subarray(4).equals(magic))
    const length = footer.readUInt32LE()
    const end = size - 8 - length
    valid(length <= maxManifest && end >= 0)
    const data = Buffer.alloc(length)
    valid((await handle.read(data, 0, length, end)).bytesRead === length)
    const entries = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(data))
    valid(Array.isArray(entries) && entries.length <= 10000)
    const dirs = new Set(['']), seen = new Set()
    let offset = 0
    for (const entry of entries) {
      valid(typeof entry?.path === 'string' && entry.path.length <= 1024)
      const parts = entry.path.split('/')
      valid(parts.length <= 64)
      parts.forEach(checkName)
      parts.pop()
      const key = entry.path.toUpperCase()
      valid(dirs.has(parts.join('/')) && !seen.has(key))
      seen.add(key)
      if (entry.size === null) dirs.add(entry.path)
      else {
        valid(Number.isSafeInteger(entry.size) && entry.size >= 0 && typeof entry.sha256 === 'string' && /^[a-f0-9]{64}$/.test(entry.sha256))
        offset += entry.size
        valid(offset <= end)
      }
    }
    valid(offset === end)
    return entries
  } finally { await handle.close() }
}

async function unpack(file, size, destination) {
  const entries = await manifestOf(file, size)
  const stage = await fs.mkdtemp(path.join(path.dirname(destination), '.luoxun-'))
  try {
    let offset = 0
    for (const entry of entries) {
      const target = path.join(stage, entry.path)
      if (entry.size === null) await fs.mkdir(target)
      else {
        if (entry.size) {
          await pipeline(createReadStream(file, { start: offset, end: offset + entry.size - 1 }),
            createWriteStream(target, { flags: 'wx' }))
        } else await fs.writeFile(target, '', { flag: 'wx' })
        offset += entry.size
        valid(await hash(target, entry.size) === entry.sha256)
      }
    }
    if (await fs.lstat(destination).catch(e => { if (e.code !== 'ENOENT') throw e })) throw Error('目标已存在，请另选文件夹名称')
    await fs.rename(stage, destination)
  } catch (err) {
    await fs.rm(stage, { recursive: true, force: true })
    throw err
  }
}
module.exports = { pack, unpack, hash, limit, checkName }
