import { onBeforeUnmount, ref } from 'vue'
import { me, raw, serverBase } from '../api'

export interface Transfer {
  folder: boolean
  id: string; file_id: string; name: string; size: number; created_at: string
  sender_id: number; sender_name: string; recipient_id: number; recipient_name: string
  sender_sha256: string; server_sha256: string; recipient_sha256: string; status: string
}
interface Upload {
  upload_id: string; file_id: string; size: number; chunk_size: number; received_bytes: number
  missing_indices: number[]; status: string; server_sha256: string
}
interface Task {
  folder?: boolean
  key: string; name: string; sha: string; size: number; offset: number; disconnected?: string
  recipient?: number; upload?: string; file?: File
  transfer?: string; object?: string; saved?: boolean; digest?: string
}
type Local = {
  restore(scope: string): Promise<Task | null>
  pick(scope: string, recipient: number): Promise<Task | null>
  pickFolder(scope: string, recipient: number): Promise<Task | null>
  save(scope: string, item: Transfer): Promise<Task | null>
  resume(scope: string, key: string): Promise<Task>
  read(scope: string, key: string, offset: number, size: number): Promise<Uint8Array<ArrayBuffer>>
  append(scope: string, key: string, offset: number, data: Uint8Array): Promise<void>
  finish(scope: string, key: string): Promise<string>
  reset(scope: string, key: string): Promise<void>
  checkpoint(scope: string, key: string, event: string, upload: string, offset: number, chunk: number, index: number): Promise<void>
  remove(scope: string, key: string): Promise<void>
}
const local = (window as Window & { localFiles?: Local }).localFiles
export const desktop = !!local
const block = 4 * 1024 ** 2
export const webLimit = 20 * 1024 ** 2

async function hash(blob: Blob) {
  if (blob.size > webLimit) throw Error('网页端仅支持 20 MiB 以内的文件')
  if (!crypto.subtle) throw Error('请通过 HTTPS 访问，或使用桌面端进行 SHA-256 校验')
  const digest = await crypto.subtle.digest('SHA-256', await blob.arrayBuffer())
  return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('')
}
export function saveBlob(blob: Blob, name: string) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 60000)
}

export function useTransfer(refresh: () => void) {
  const owner = me.value!.id
  const scope = `${serverBase}|${owner}`
  const task = ref<Task | null>(null)
  const busy = ref(false), retry = ref(false), phase = ref(''), error = ref('')
  const records: string[] = []
  const chunks: ArrayBuffer[] = []
  const session = new AbortController()
  onBeforeUnmount(() => session.abort())
  function active() {
    if (session.signal.aborted || me.value?.id !== owner || scope !== `${serverBase}|${owner}`) throw Error('登录状态已变更')
  }
  function trace(t: Task, event: string, chunk = 0, index = 0, offset = t.offset) {
    if (local) return local.checkpoint(scope, t.key, event, t.upload || '', offset, chunk, index)
    records.push(JSON.stringify({ time: new Date(), event, upload: t.upload, transfer: t.transfer, size: t.size, offset, chunk, index }))
  }
  function exportLog() {
    saveBlob(new Blob([records.join('\n') + '\n']), 'transfer-events.jsonl')
  }
  async function request(path: string, init: RequestInit = {}) {
    active()
    const signal = AbortSignal.any([session.signal, AbortSignal.timeout(90000)])
    const res = await raw(path, { ...init, signal })
    if (!res.ok) {
      const data = await res.json().catch(() => null)
      const text = data?.error?.message || data?.message || data?.detail || `请求失败（${res.status}）`
      if (res.status >= 500 || res.status === 408 || res.status === 429) throw new TypeError(text)
      throw Error(text)
    }
    return res
  }
  async function json<T>(path: string, body?: unknown): Promise<T> {
    const init = body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
    return (await request(path, init)).json()
  }
  async function upload(t: Task) {
    phase.value = '核对服务器分块'
    const query = t.disconnected ? `?disconnected_at=${encodeURIComponent(t.disconnected)}` : ''
    const info = t.upload ? await json<Upload>(`files/uploads/${t.upload}${query}`)
      : await json<Upload>('files/uploads', { name: t.name, size: t.size, mime: t.folder ? 'application/vnd.luoxun.folder-v1' : t.file?.type })
    const n = info.chunk_size
    if (info.size !== t.size || !Number.isSafeInteger(n) || n < 1 || n > 2 * block) throw Error('分块参数不匹配')
    t.upload = info.upload_id
    t.offset = info.received_bytes
    t.disconnected = undefined
    await trace(t, 'start', n)
    for (const index of info.missing_indices) {
      const offset = index * n, end = Math.min(offset + n, t.size)
      if (!Number.isSafeInteger(index) || index < 0 || offset >= end) throw Error('分块索引异常')
      phase.value = `正在上传 · 第 ${index + 1} 块`
      const body = local ? await local.read(scope, t.key, offset, end - offset) : t.file!.slice(offset, end)
      await trace(t, 'request', end - offset, index, offset)
      const response = await request(`files/uploads/${t.upload}/chunks/${index}`, {
        method: 'PUT', body, headers: { 'Content-Type': 'application/octet-stream', 'Content-Range': `bytes ${offset}-${end - 1}/${t.size}` },
      })
      t.offset = (await response.json()).received_bytes
      await trace(t, 'ack', end - offset, index)
    }
    phase.value = '服务器合并并校验'
    const done = await json<Upload>(`files/uploads/${t.upload}/complete`, { sha256: t.sha })
    if (done.status !== 'completed' || done.server_sha256 !== t.sha) throw Error('服务器摘要不一致，未发送')
    await json('transfers', { file_id: done.file_id, recipient_id: t.recipient })
    await trace(t, 'sent')
    phase.value = '已发送，等待接收方复核'
  }
  async function download(t: Task) {
    if (!t.saved && !t.digest) {
      phase.value = '正在接收'
      await trace(t, 'start', block)
      for (let index = Math.floor(t.offset / block); t.offset < t.size || (!t.size && index === 0); index++) {
        const end = Math.min(t.offset + block, t.size)
        await trace(t, 'request', end - t.offset, index)
        const res = await request(`files/${t.object}/content`, t.size ? { headers: { Range: `bytes=${t.offset}-${end - 1}` } } : {})
        const range = `bytes ${t.offset}-${end - 1}/${t.size}`
        if (res.headers.get('etag') !== `"${t.sha}"` || (t.size && (res.status !== 206 || res.headers.get('content-range') !== range))) {
          await res.body?.cancel()
          await local?.reset(scope, t.key)
          chunks.length = t.offset = 0
          throw Error('文件标识或续传范围异常，已丢弃临时内容')
        }
        const data = await res.arrayBuffer()
        if (data.byteLength !== end - t.offset) throw Error('接收长度不符，请继续')
        if (local) await local.append(scope, t.key, t.offset, new Uint8Array(data))
        else chunks.push(data)
        t.offset = end
        await trace(t, 'ack', data.byteLength, index)
      }
      phase.value = t.folder ? '正在还原目录并逐文件校验 SHA-256' : '正在校验 SHA-256'
      if (!local) {
        const blob = new Blob(chunks)
        if (await hash(blob) !== t.sha) {
          chunks.length = t.offset = 0
          throw Error('下载校验失败，请重新下载')
        }
        saveBlob(blob, t.name)
        phase.value = '待验证 · 保存后请重新选择该文件复核'
        return
      }
      t.digest = await local.finish(scope, t.key)
      t.saved = t.digest === t.sha
    }
    phase.value = '提交本地校验结果'
    const result = await json<Transfer>(`transfers/${t.transfer}/verification`, { sha256: t.digest || t.sha })
    if (result.status !== 'completed' || result.recipient_sha256 !== t.sha) {
      await trace(t, 'mismatch')
      t.digest = undefined
      t.offset = chunks.length = 0
      throw Error('本地文件 SHA-256 不一致，请重新下载或复核')
    }
    await trace(t, 'verified')
    phase.value = '校验通过 · 三端摘要一致'
  }
  async function run(prepare: () => Promise<Task | null>, execute = true) {
    if (busy.value) return
    busy.value = true
    retry.value = false
    phase.value = error.value = ''
    try {
      task.value = await prepare()
      const t = task.value
      if (!t) return
      if (!execute) { phase.value = '上次任务尚未结束，请继续'; return }
      active()
      if (t.transfer) {
        await download(t)
      } else await upload(t)
      await local?.remove(scope, t.key)
      task.value = null
      chunks.length = 0
    } catch (e) {
      const t = task.value
      retry.value = !!t && (e instanceof TypeError || (e instanceof DOMException && ['TimeoutError','AbortError'].includes(e.name)))
      phase.value = retry.value ? '传输暂停 · 连接恢复后重试' : ''
      error.value = e instanceof Error ? e.message : '文件操作失败'
      if (retry.value && t) {
        t.disconnected = new Date().toISOString()
        try { await trace(t, 'interrupt') } catch { error.value = '未能保存中断记录，请检查磁盘' }
      }
    } finally {
      busy.value = false
      if (!session.signal.aborted) refresh()
    }
  }
  function send(recipient: number, file?: File, folder = false) {
    return run(async () => {
      if (local && folder) {
        phase.value = '选择文件夹并生成传输快照'
        return local.pickFolder(scope, recipient)
      }
      phase.value = '选择文件并计算摘要'
      if (local) return local.pick(scope, recipient)
      const sha = await hash(file!)
      if (task.value) {
        if (sha !== task.value.sha || file!.size !== task.value.size) throw Error('不是原始文件，不能续传')
        return { ...task.value, file }
      }
      return { key: '', name: file!.name, size: file!.size, sha, offset: 0, recipient, file }
    })
  }
  function receive(item: Transfer, file?: File) {
    return run(async () => {
      if (local) return local.save(scope, { ...item })
      if (item.size > webLimit || !crypto.subtle) throw Error('请使用桌面端，或在 HTTPS 网页收取 20 MiB 以内的文件')
      return { key: '', name: item.name, size: item.size, sha: item.server_sha256, offset: 0, transfer: item.id,
        object: item.file_id, digest: file ? await hash(file) : undefined }
    })
  }
  function resume() {
    return run(async () => {
      phase.value = '核对本地文件'
      return local ? local.resume(scope, task.value!.key) : task.value
    })
  }
  function discard() {
    return run(async () => {
      await local?.remove(scope, task.value!.key)
      chunks.length = 0
      return null
    })
  }
  if (local) void run(() => local.restore(scope), false)
  return { task, busy, error, phase, retry, send, receive, resume, discard, exportLog }
}
