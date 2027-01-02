<script setup lang="ts">
import { computed, ref } from 'vue'
import { api, config, me, onEvent } from './api'
import { desktop, useTransfer, webLimit, type Transfer } from './files/transfer'
import { useNotifications } from './notifications'
import ThemeLoader from './theme/ThemeLoader.vue'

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
    <div v-if="!rows.length && !issue" class="empty">
      <ThemeLoader v-if="loading" compact label="正在同步文件…" />
      <span v-else>{{ inbox ? '还没有收到文件' : '还没有发送记录' }}</span>
    </div>
    <article v-for="row in rows" :key="row.id">
      <div class="summary">
        <div class="sheet" aria-hidden="true">{{ row.name.includes('.') ? row.name.split('.').pop()?.slice(0, 4).toUpperCase() : 'FILE' }}</div>
        <div class="info">
          <strong>{{ row.folder ? '文件夹 · ' : '' }}{{ row.name }}</strong>
          <p>{{ inbox ? `来自 ${row.sender_name}` : `发给 ${row.recipient_name}` }} · {{ size(row.size) }} · {{ clock.format(new Date(row.created_at)) }}</p>
        </div>
        <span :class="row.status">{{ statuses[row.status] }}</span>
        <div v-if="inbox" class="actions">
          <small v-if="!desktop && row.size > webLimit">超过 20 MiB，请用桌面端接收</small>
          <template v-else>
            <button :disabled="busy || !!task" @click="receive(row)">{{ row.folder ? (desktop ? '保存文件夹' : '下载 ZIP') : row.status === 'created' ? '下载' : '重新下载' }}</button>
            <button v-if="!desktop && row.status === 'downloading'" :disabled="busy || !!task" class="primary" @click="review(row)">{{ row.folder ? '选取原始 ZIP 复核' : '选取已保存文件复核' }}</button>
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
.files { height: 100%; width: 100%; overflow: auto; padding: clamp(22px, 3.8vw, 52px) clamp(20px, 4vw, 56px); color: var(--ink); container-type: inline-size; background: transparent; }
header, .dispatch, .summary, .actions, .tabs { display: flex; align-items: center; gap: 14px; }
header { justify-content: space-between; margin-bottom: 24px; }
h1 { margin: 5px 0 0; color: var(--ink-strong); font: 600 clamp(26px, 3vw, 34px)/1.3 var(--font-display); letter-spacing: .06em; }
small, .sheet, details p { font: 12px/1.6 var(--font-mono); letter-spacing: .02em; }
header small { color: var(--accent); letter-spacing: .14em; }
button, select { padding: 9px 15px; color: var(--ink); background: var(--input-bg); border: 1px solid var(--line); border-radius: 9px; cursor: pointer; font: inherit; font-size: 13.5px; }
button:hover:not(:disabled), select:hover:not(:disabled) { border-color: var(--line-strong); }
button:disabled, select:disabled { cursor: not-allowed; opacity: .5; }
.primary { color: var(--accent-contrast); background: var(--accent); border-color: transparent; font-weight: 600; }
.primary:hover:not(:disabled) { border-color: transparent; background: var(--accent-strong); }
.quiet { color: var(--muted); background: transparent; border-color: transparent; padding-inline: 6px; }
.quiet:hover:not(:disabled) { border-color: transparent; color: var(--accent); background: transparent; }
.dispatch { flex-wrap: wrap; padding: 22px; border: 1px solid var(--line); border-radius: 16px; background: var(--paper); box-shadow: var(--shadow-sm); }
.stamp { display: grid; place-items: center; flex: none; width: 58px; height: 58px; border-radius: 15px; background: var(--accent-soft); color: var(--accent); line-height: 0; }
.instructions { flex: 1 1 225px; }
.instructions strong { color: var(--ink-strong); font-size: 15px; font-weight: 600; letter-spacing: .04em; }
select { width: clamp(138px, 20%, 225px); min-width: 0; background-color: var(--input-bg); color: var(--ink); }
p { margin: 5px 0 0; color: var(--muted); font-size: 13px; line-height: 1.6; }
.activity { margin-top: 16px; padding: 13px 16px; border: 1px solid var(--line); border-left: 3px solid var(--accent); border-radius: 0 12px 12px 0; background: var(--paper); overflow-wrap: anywhere; }
progress { width: 100%; height: 9px; accent-color: var(--accent); }
.actions { gap: 8px; flex-wrap: wrap; }
.activity .actions { margin-top: 8px; }
.tabs { gap: 20px; margin-top: 24px; border-bottom: 1px solid var(--line); }
.tabs button { border: 0; border-bottom: 2px solid transparent; border-radius: 0; background: transparent; padding: 13px 2px; color: var(--muted); }
.tabs [aria-pressed=true] { border-color: var(--accent); color: var(--ink-strong); font-weight: 700; }
.tabs .quiet { margin-left: auto; }
.empty { padding: 12vh 0; color: var(--muted); text-align: center; }
article { padding: 18px 2px; border-bottom: 1px solid var(--line); }
.sheet { flex: none; width: 42px; height: 49px; padding-top: 16px; color: var(--accent); text-align: center; background: linear-gradient(45deg, var(--line) 50%, transparent 50%) top right / 11px 11px no-repeat, var(--accent-soft); clip-path: polygon(0 0, 29px 0, 100% 11px, 100% 100%, 0 100%); }
.info { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.info strong { color: var(--ink-strong); font-size: 14px; font-weight: 600; }
.summary > span { color: var(--muted); font-size: 13px; }
.summary > .completed { color: var(--success); font-weight: 600; }
.warn, .failed { color: var(--danger); }
details { margin: 8px 0 0 56px; overflow-wrap: anywhere; }
summary { width: fit-content; cursor: pointer; color: var(--muted); font-size: 12px; }
@container (max-width: 630px) {
  .stamp, .sheet { display: none; }
  .dispatch { padding: 16px 13px; gap: 10px; }
  .instructions { flex-basis: 100%; }
  select { flex: 1; }
  .summary { flex-wrap: wrap; gap: 10px; }
  .info { flex-basis: 65%; }
  .actions { width: 100%; }
  details { margin-left: 0; }
  button, select { min-height: 42px; padding: 10px; }
}
</style>
