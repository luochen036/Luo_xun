import JSZip from 'jszip'

function valid(ok: unknown): asserts ok {
  if (!ok) throw Error('文件夹清单、路径或文件内容异常，无法生成 ZIP')
}

function checkName(name: string) {
  valid(name.length && name.length <= 255 && !/[\\/:*?"<>|\x00-\x1f\uD800-\uDFFF]|[. ]$/u.test(name) &&
    !/^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³]) *(\.|$)/i.test(name))
}

// Match electron/folder.cjs: concatenated bytes, JSON manifest, uint32 LE length, LXF1.
export async function folderZip(blob: Blob, root: string) {
  checkName(root)
  valid(blob.size >= 8)
  const footer = new DataView(await blob.slice(-8).arrayBuffer())
  const length = footer.getUint32(0, true), end = blob.size - 8 - length
  valid(footer.getUint32(4) === 0x4c584631 && length <= 4 * 1024 ** 2 && end >= 0)
  const data = await blob.slice(end, -8).arrayBuffer()
  let entries: unknown
  try { entries = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(data)) }
  catch { throw Error('文件夹清单无法解析') }
  valid(Array.isArray(entries) && entries.length <= 10000)
  const dirs = new Set(['']), seen = new Set<string>()
  const zip = new JSZip()
  // Stable metadata allows exact ZIP comparison even after a page reload.
  const options = { date: new Date('2000-01-01T00:00:00Z'), createFolders: false }
  zip.file(root + '/', new Uint8Array(), { ...options, dir: true })
  let offset = 0
  for (const entry of entries) {
    valid(typeof entry?.path === 'string' && entry.path.length <= 1024)
    const path: string = entry.path, parts = path.split('/')
    valid(parts.length <= 64)
    parts.forEach(checkName)
    parts.pop()
    valid(dirs.has(parts.join('/')) && !seen.has(path.toUpperCase()))
    seen.add(path.toUpperCase())
    const name = `${root}/${path}`
    if (entry.size === null) {
      dirs.add(path)
      zip.file(name + '/', new Uint8Array(), { ...options, dir: true })
    } else {
      valid(Number.isSafeInteger(entry.size) && entry.size >= 0 && offset + entry.size <= end)
      const bytes = await blob.slice(offset, offset + entry.size).arrayBuffer()
      const digest = await crypto.subtle.digest('SHA-256', bytes)
      valid(Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('') === entry.sha256)
      zip.file(name, bytes, options)
      offset += entry.size
    }
  }
  valid(offset === end)
  return zip.generateAsync({ type: 'blob', compression: 'STORE' })
}
