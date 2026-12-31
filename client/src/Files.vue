<script setup lang="ts">
import { computed, ref } from 'vue'
import { api, config, me, onEvent } from './api'
import { desktop, useTransfer, webLimit, type Transfer } from './files/transfer'
import { useNotifications } from './notifications'

const friends = ref<{ id: number; username: string }[]>([])
const items = ref<Transfer[]>([])
const recipient = ref(0), inbox = ref(true), loading = ref(true), issue = ref('')
const { pushNotice: notify } = useNotifications()
const seenTransfers = new Set<string>()
let firstTransferLoad = true
const rows = computed(() => items.value.filter(row => (row.recipient_id === me.value?.id) === inbox.value))
const source = ref<HTMLInputElement>(), saved = ref<HTMLInputElement>()
let target: Transfer
let latest = 0
async function refresh() {
  const request = ++latest
  try {
    const [list, contacts] = await Promise.all([api<{ items: Transfer[] }>('transfers'), api<typeof friends.value>('friends')])
    if (request !== latest) return
    items.value = list.items
    for (const row of list.items) {
      if (!firstTransferLoad && row.recipient_id === me.value?.id && row.status === 'created' && !seenTransfers.has(row.id)) {
        notify({ id: `transfer:${row.id}`, kind: 'message', title: '收到新文件', text: `${row.sender_name} 发来${row.folder ? '文件夹' : '文件'}「${row.name}」` })
      }
      seenTransfers.add(row.id)
    }
    firstTransferLoad = false
    friends.value = contacts
    if (!contacts.some(u => u.id === recipient.value)) recipient.value = 0
    issue.value = ''
  } catch { if (request === latest) issue.value = '暂时无法同步文件和好友列表' }
  finally { if (request === latest) loading.value = false }
}
const { task, busy, phase, error, retry, resume, discard, send, receive, exportLog } = useTransfer(refresh)
const percent = computed(() => task.value?.size ? Math.floor(task.value.offset / task.value.size * 100) : 0)
if (!desktop) void refresh()
onEvent(type => {
  if (type === 'sync' && retry.value && !busy.value) void resume()
  if (type === 'sync' || type === 'transfer.updated' || type === 'friends.changed' || type === 'message.created') void refresh()
})
function choose(event: Event, verify = false) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (verify) void receive(target, file)
  else void send(recipient.value, file)
}
function review(row: Transfer) {
  target = row
  saved.value?.click()
}
function size(n: number) {
  return n < 1024 ? `${n} B` : n < 1024 ** 2 ? `${(n / 1024).toFixed(1)} KiB` : `${(n / 1024 ** 2).toFixed(2)} MiB`
}
const statuses: Record<string, string> = { created: '待接收', downloading: '待验证', failed: '校验失败', completed: '已验证' }
const clock = new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
</script>

<template>
  <section class="files">
    <header>
      <div><small>TRANSFER / SHA-256</small><h1>文件中心</h1></div>
      <button v-if="!desktop" class="quiet" @click="exportLog">导出传输日志</button>
    </header>
    <div class="dispatch">
      <div class="stamp" aria-hidden="true">
        <svg width="52" height="52" viewBox="0 0 52 52" fill="none" stroke="currentColor" stroke-width="1.7">
          <path d="M4 12h16l5 6h21v25H4zM4 23h42M11 33h14m-5-5 5 5-5 5m12-5h7"/>
        </svg>
      </div>
      <div class="instructions">
        <strong>发送文件</strong>
        <p>{{ desktop ? `单文件或文件夹（含清单）≤ ${Math.min(512, config.max_upload_mb)} MiB · 支持续传` : `单文件 ≤ ${Math.min(20, config.max_upload_mb)} MiB · 保存后需重新选取复核` }}</p>
      </div>
      <select v-model="recipient" aria-label="接收人" :disabled="busy || !!task || !friends.length">
        <option :value="0" disabled>{{ friends.length ? '选择好友' : '请先添加好友' }}</option>
        <option v-for="user in friends" :key="user.id" :value="user.id">{{ user.username }}</option>
      </select>
      <button class="primary" :disabled="!recipient || busy || !!task" @click="desktop ? send(recipient) : source?.click()">选文件发送</button>
      <button v-if="desktop" :disabled="!recipient || busy || !!task" @click="send(recipient, undefined, true)">选文件夹发送</button>
      <input ref="source" type="file" hidden @change="choose($event)">
      <input ref="saved" type="file" hidden @change="choose($event, true)">
    </div>
    <div v-if="task || phase || error" class="activity" role="status">
      <strong v-if="task">{{ task.name }}</strong>
      <p v-if="phase">{{ phase }}</p>
      <p v-if="error" class="warn">{{ error }}</p>
      <template v-if="task">
        <progress aria-label="传输字节进度" :value="task.offset" :max="task.size || 1" />
        <small>{{ task.offset.toLocaleString() }} / {{ task.size.toLocaleString() }} B · {{ percent }}%</small>
        <div v-if="!busy" class="actions">
          <button @click="resume">继续</button>
          <button v-if="!desktop && !task.transfer" @click="source?.click()">重选原文件</button>
          <button class="quiet" @click="discard">移除本地任务</button>
        </div>
      </template>
    </div>
    <div class="tabs">
      <button :aria-pressed="inbox" @click="inbox = true">收到的文件</button>
      <button :aria-pressed="!inbox" @click="inbox = false">我的发送</button>
      <button class="quiet" @click="refresh">刷新</button>
    </div>
    <p v-if="issue" class="warn" role="alert">{{ issue }}</p>
    <p v-if="!rows.length && !issue" class="empty">{{ loading ? '正在同步…' : inbox ? '还没有收到文件' : '还没有发送记录' }}</p>
    <article v-for="row in rows" :key="row.id">
      <div class="summary">
        <div class="sheet" aria-hidden="true">{{ row.name.includes('.') ? row.name.split('.').pop()?.slice(0, 4).toUpperCase() : 'FILE' }}</div>
        <div class="info">
          <strong>{{ row.folder ? '文件夹 · ' : '' }}{{ row.name }}</strong>
          <p>{{ inbox ? `来自 ${row.sender_name}` : `发给 ${row.recipient_name}` }} · {{ size(row.size) }} · {{ clock.format(new Date(row.created_at)) }}</p>
        </div>
        <span :class="row.status">{{ statuses[row.status] }}</span>
        <div v-if="inbox" class="actions">
          <small v-if="!desktop && (row.folder || row.size > webLimit)">请用桌面端接收</small>
          <template v-else>
            <button :disabled="busy || !!task" @click="receive(row)">{{ row.folder ? '保存文件夹' : row.status === 'created' ? '下载' : '重新下载' }}</button>
            <button v-if="!desktop && row.status === 'downloading'" :disabled="busy || !!task" class="primary" @click="review(row)">选取已保存文件复核</button>
          </template>
        </div>
      </div>
      <details>
        <summary>{{ row.folder ? '核对文件夹传输包 SHA-256' : '核对 SHA-256' }}</summary>
        <p>传输 ID　{{ row.id }}</p>
        <p>发送端　{{ row.sender_sha256 }}</p>
        <p>服务器　{{ row.server_sha256 }}</p>
        <p>接收端　{{ row.recipient_sha256 || '待验证' }}</p>
      </details>
    </article>
  </section>
</template>

<style scoped>
.files { height: 100%; width: 100%; overflow: auto; padding: clamp(18px, 4vw, 52px); color: var(--ink); container-type: inline-size; }
header,.dispatch,.summary,.actions,.tabs { display:flex; align-items:center; gap:14px }
header { justify-content:space-between; margin-bottom:24px }
h1 { margin:5px 0 0; font: bold 30px/1.3 'Songti SC',SimSun,serif; letter-spacing:.04em }
small,.sheet,details p { font:12px/1.6 Consolas,monospace; letter-spacing:.02em }
header small { color:var(--accent); letter-spacing:.14em }
button,select { padding:9px 15px; color:var(--ink); background:var(--paper); border:1px solid var(--line); border-radius:6px; cursor:pointer; font:inherit; font-size:14px }
button:hover:not(:disabled) { border-color:var(--accent) }
button:disabled,select:disabled { cursor:not-allowed; opacity:.55 }
.primary { color:white; background:var(--accent); border-color:transparent }
.quiet { color:var(--muted); background:none; border-color:transparent; padding-inline:6px }
.dispatch { padding:22px; background:color-mix(in srgb,var(--accent) 6%,var(--paper)); border-block:1px solid var(--line); flex-wrap:wrap }
.stamp { color:var(--accent); line-height:0 }
.instructions { flex:1 1 225px }
select { width:clamp(138px,20%,225px); min-width:0 }
p { margin:5px 0 0; color:var(--muted); font-size:13px; line-height:1.6 }
.activity { margin-top:16px; border-left:3px solid var(--accent); padding:4px 14px; overflow-wrap:anywhere }
progress { width:100%; height:9px; accent-color:var(--accent) }
.actions { gap:8px; flex-wrap:wrap }
.activity .actions { margin-top:8px }
.tabs { gap:20px; margin-top:24px; border-bottom:1px solid var(--line) }
.tabs button { border:0; border-bottom:2px solid transparent; border-radius:0; background:transparent; padding:14px 0; color:var(--muted) }
.tabs [aria-pressed=true] { border-color:var(--accent); color:var(--ink); font-weight:bold }
.tabs .quiet { margin-left:auto }
.empty { padding:12vh 0; text-align:center }
article { border-bottom:1px solid var(--line); padding:20px 0 }
.sheet { flex:none; width:40px; padding-top:16px; height:47px; text-align:center; color:var(--accent); background:linear-gradient(45deg, var(--line) 50%, transparent 50%) top right / 11px 11px no-repeat, color-mix(in srgb,var(--accent) 8%,var(--paper)); clip-path:polygon(0 0,29px 0,100% 11px,100% 100%,0 100%) }
.info { flex:1; min-width:0; overflow-wrap:anywhere }
span { color:var(--muted); font-size:13px }
.completed { color:var(--accent) }
.warn,.failed { color:#a63e22 }
details { margin:8px 0 0 54px; overflow-wrap:anywhere }
summary { cursor:pointer; color:var(--muted); font-size:12px; width:fit-content }
@container (max-width: 630px) {
  .stamp,.sheet { display:none }
  .dispatch { padding:16px 12px; gap:10px }
  .instructions { flex-basis:100% }
  select { flex:1 }
  .summary { flex-wrap:wrap; gap:10px }
  .info { flex-basis:65% }
  .actions { width:100% }
  details { margin-left:0 }
  button,select { padding:10px; min-height:42px }
}
</style>
