<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { api, me, onEvent, raw, type PresenceStatus } from './api'
import { desktop, useTransfer, webLimit, type ChatTarget, type Download, type Transfer } from './files/transfer'
import { useNotifications } from './notifications'

type Person = { id: number; username: string; status?: PresenceStatus; text?: string }
type Invite = { id: number; from_user: Person; to_user: Person }
type Chat = { id: number; name: string; type: 'direct' | 'group'; owner_id: number | null; members: Person[]; latest_seq: number }
type Envelope = { conversation_id: number; client_msg_id: string; content: string }
type Attachment = { name: string; size: number; mime: string; folder: boolean; image: boolean; server_sha256: string }
type Message = Envelope & { id: number; seq: number; sender_id: number; created_at: string; attachment: Attachment | null }
type Pending = Envelope & { error: string }
type Page = { items: Message[]; has_more: boolean }
const friends = ref<Person[]>([]), requests = ref<Invite[]>([]), chats = ref<Chat[]>([])
const selected = ref(0), chat = computed(() => chats.value.find(c => c.id === selected.value))
const peer = computed(() => chat.value?.type === 'direct' ? chat.value.members.find(u => u.id !== me.value?.id) : undefined)
const inbox = computed(() => requests.value.filter(r => r.to_user.id === me.value?.id))
const contacts = ref(false), filter = ref(''), warning = ref(''), loading = ref(true)
const { pushNotice: notify } = useNotifications()
const stream = ref<HTMLElement>(), editor = ref<HTMLTextAreaElement>()
const drafts = reactive<Record<number, string>>({}), pending = ref<Pending[]>([])
const logs = reactive<Record<number, Message[]>>({})
const messages = computed(() => logs[selected.value] ?? [])
const unsent = computed(() => pending.value.filter(p => p.conversation_id === selected.value))
const visible = computed(() => chats.value.filter(c => c.name.toLowerCase().includes(filter.value.trim().toLowerCase())))
const modal = ref<HTMLDialogElement>(), mode = ref<'添加好友' | '新建群聊' | '群成员'>('添加好友')
const keyword = ref(''), matches = ref<Person[]>([]), searched = ref(false), groupName = ref('')
const chosen = ref<number[]>([]), busy = ref(false), issue = ref('')
const choices = computed(() => friends.value.filter(p => mode.value !== '群成员' || !chat.value?.members.some(u => u.id === p.id)))
const time = new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
const describe = (e: unknown) => e instanceof Error ? e.message : '请求失败，请重试'
const path = (id: number) => `conversations/${id}/messages`
const last = (id: number) => logs[id]?.at(-1)?.seq ?? 0
function presenceText(person?: Person) {
  if (!person || person.status === 'offline') return '离线'
  if (person.status === 'custom') return person.text || '自定义'
  return '在线'
}
function applyPresence(data: {user_id:number;status:PresenceStatus;text:string}) {
  const person = friends.value.find(f => f.id === data.user_id)
  if (person) { person.status = data.status; person.text = data.text }
  for (const room of chats.value) {
    const member = room.members.find(u => u.id === data.user_id)
    if (member) { member.status = data.status; member.text = data.text }
  }
}
const metrics = ['event,unix_ms,observer_id,conversation_id,client_msg_id,seq']
function record(event: string, m: Envelope, seq = '') {
  metrics.push([event, Date.now(), me.value?.id, m.conversation_id, m.client_msg_id, seq].join(','))
}
function download() {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([metrics.join('\n')], { type: 'text/csv' }))
  a.download = `chat-${me.value?.id}-${Date.now()}.csv`
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

let generation = 0
async function refresh() {
  const version = ++generation
  const first = loading.value
  const knownRooms = new Set(chats.value.map(room => room.id))
  const knownInvites = new Set(requests.value.filter(request => request.to_user.id === me.value?.id).map(request => request.id))
  try {
    const [rooms, people, invites] = await Promise.all([api<Chat[]>('conversations'), api<Person[]>('friends'), api<Invite[]>('friends/requests')])
    if (version !== generation) return
    for (const request of invites) {
      if (request.to_user.id === me.value?.id && !knownInvites.has(request.id)) {
        notify({ id: `friend-request:${request.id}`, kind: 'invite', title: '新的好友申请', text: `${request.from_user.username} 请求添加你为好友` })
      }
    }
    for (const room of rooms) {
      if (!first && !knownRooms.has(room.id) && room.type === 'group' && room.owner_id !== me.value?.id) {
        notify({ id: `conversation:${room.id}`, kind: 'invite', title: '新的群聊', text: `你已被邀请加入群聊「${room.name}」` })
      }
    }
    for (const room of rooms) {
      room.latest_seq = Math.max(room.latest_seq, chats.value.find(c => c.id === room.id)?.latest_seq ?? 0)
    }
    chats.value = rooms
    friends.value = people
    requests.value = invites
    warning.value = ''
    if (chat.value) pull(chat.value.id)
  } catch (e) { if (version === generation) warning.value = describe(e) }
  finally { if (version === generation) loading.value = false }
}

const {
  task: transferTask, busy: transferBusy, phase: transferPhase, error: transferError, retry: transferRetry,
  send: sendTransfer, sendImage, receive: receiveTransfer, resume: resumeTransfer, discard: discardTransfer,
} = useTransfer(refresh, undefined, 'chat')
const transferPercent = computed(() => {
  const t = transferTask.value
  if (!t) return 0
  return t.size ? Math.min(100, Math.floor(t.offset / t.size * 100)) : 100
})
const transferVisible = computed(() => !!transferTask.value || !!transferError.value ||
  (!!transferPhase.value && transferPhase.value !== '附件已发送'))
const fileInput = ref<HTMLInputElement>(), imageInput = ref<HTMLInputElement>(), savedInput = ref<HTMLInputElement>()
const imageDraft = ref<{ file: File; url: string } | null>(null), imageError = ref('')
const viewerDialog = ref<HTMLDialogElement>()
const viewer = ref<{ url: string; name: string; message?: Message } | null>(null)
const viewerMessage = computed(() => viewer.value?.message ?? null)
const imageUrls = reactive<Record<number, string>>({}), imageErrors = reactive<Record<number, string>>({})
const loadingImages = new Set<number>()
const lastDownload = ref<Download | null>(null)

onMounted(refresh)
onEvent((type, data) => {
  if (type === 'message.created') receive(data)
  if (type === 'presence.changed') applyPresence(data)
  if (type === 'sync' && transferRetry.value && !transferBusy.value) void resumeTransfer()
  if (['sync', 'friends.changed', 'conversation.changed'].includes(type)) refresh()
})

function open(id: number) {
  selected.value = id
  contacts.value = false
  if (!transferTask.value && !transferBusy.value) transferPhase.value = ''
  pull(id)
  bottom()
}
async function bottom() {
  await nextTick()
  if (stream.value) stream.value.scrollTop = stream.value.scrollHeight
}
function confirmed(m: Message) {
  if (m.sender_id === me.value?.id) pending.value = pending.value.filter(p => p.client_msg_id !== m.client_msg_id)
}
function notifyMessage(m: Message, room: Chat) {
  if (m.sender_id === me.value?.id) return
  const sender = room.members.find(user => user.id === m.sender_id)?.username ?? `用户 ${m.sender_id}`
  const body = m.attachment
    ? m.attachment.image ? '[图片]' : m.attachment.folder ? `[文件夹] ${m.attachment.name}` : `[文件] ${m.attachment.name}`
    : m.content
  const preview = m.attachment && m.content ? `${body} · ${m.content}` : body
  notify({
    id: `message:${m.id}`, kind: 'message',
    title: room.type === 'group' ? `${room.name} · ${sender} 发来新消息` : `${sender} 发来新消息`,
    text: preview.slice(0, 200),
  })
}
function receive(m: Message) {
  confirmed(m)
  const room = chats.value.find(c => c.id === m.conversation_id)
  if (!room) { refresh(); return }
  room.latest_seq = Math.max(room.latest_seq, m.seq)
  notifyMessage(m, room)
  if (selected.value !== room.id || m.seq <= last(room.id)) return
  if (!logs[room.id] || m.seq !== last(room.id) + 1) { pull(room.id); return }
  const el = stream.value
  const follow = !el || el.scrollHeight - el.scrollTop - el.clientHeight < 90 || m.sender_id === me.value?.id
  logs[room.id].push(m)
  if (m.attachment?.image) void ensureImage(m)
  if (follow) bottom()
  nextTick(() => {
    if (selected.value === room.id && stream.value?.getClientRects().length && !document.hidden) record('render', m, String(m.seq))
  })
}

// Never jump over a missing seq, even if a later WebSocket event beats the HTTP reply.
const pulling = reactive(new Set<number>())
async function pull(id: number) {
  const room = () => chats.value.find(c => c.id === id)
  if (pulling.has(id)) return
  pulling.add(id)
  try {
    if (!logs[id]) {
      const page = await api<Page>(path(id))
      logs[id] = page.items.reverse()
      page.items.forEach(confirmed)
      ensureImages()
      if (id === selected.value) bottom()
    }
    while (id === selected.value && last(id) < (room()?.latest_seq ?? 0)) {
      const cursor = last(id)
      const page = await api<Page>(`${path(id)}?after_seq=${cursor}`)
      page.items.forEach(receive)
      if (last(id) === cursor) break
    }
  } catch (e) { warning.value = describe(e) }
  finally { pulling.delete(id) }
}
const older = ref(false)
async function history() {
  const id = selected.value, first = logs[id][0].seq
  older.value = true
  try {
    const page = await api<Page>(`${path(id)}?before_seq=${first}`)
    const el = stream.value, height = el?.scrollHeight ?? 0
    logs[id].unshift(...page.items.reverse())
    page.items.forEach(confirmed)
    ensureImages()
    await nextTick()
    if (selected.value === id && el) el.scrollTop += el.scrollHeight - height
  } catch (e) { warning.value = describe(e) }
  finally { older.value = false }
}
function messageId() {
  if (crypto.randomUUID) return crypto.randomUUID()
  // LAN HTTP pages may only have getRandomValues. DRF accepts compact UUIDs.
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 15) | 64
  bytes[8] = (bytes[8] & 63) | 128
  const hex = Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('')
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, '$1-$2-$3-$4-$5')
}
function size(n: number) {
  return n < 1024 ? `${n} B` : n < 1024 ** 2 ? `${(n / 1024).toFixed(1)} KiB` : `${(n / 1024 ** 2).toFixed(2)} MiB`
}
function dropImageDraft() {
  if (imageDraft.value) URL.revokeObjectURL(imageDraft.value.url)
  imageDraft.value = null
}
function ensureImages() {
  for (const message of messages.value) if (message.attachment?.image) void ensureImage(message)
}
async function ensureImage(message: Message, retry = false) {
  const info = message.attachment
  if (retry) delete imageErrors[message.id]
  if (!info?.image || imageUrls[message.id] || imageErrors[message.id] || loadingImages.has(message.id)) return
  loadingImages.add(message.id)
  try {
    const response = await raw(`messages/${message.id}/attachment`)
    if (!response.ok) {
      let detail = ''
      try { detail = (await response.json()).detail || '' } catch { /* no JSON body */ }
      throw Error(detail || `图片加载失败（${response.status}）`)
    }
    const blob = await response.blob()
    imageUrls[message.id] = URL.createObjectURL(new Blob([blob], { type: info.mime || 'image/*' }))
  } catch (e) {
    imageErrors[message.id] = e instanceof Error ? e.message : '图片加载失败'
  } finally {
    loadingImages.delete(message.id)
  }
}
async function openImagePreview(message: Message) {
  if (!message.attachment?.image) return
  if (!imageUrls[message.id]) await ensureImage(message, true)
  if (!imageUrls[message.id]) return
  viewer.value = { url: imageUrls[message.id], name: message.attachment.name, message }
  await nextTick()
  if (viewerDialog.value && !viewerDialog.value.open) viewerDialog.value.showModal()
}
function showDraftPreview() {
  if (!imageDraft.value) return
  viewer.value = { url: imageDraft.value.url, name: imageDraft.value.file.name }
  void nextTick(() => { if (viewerDialog.value && !viewerDialog.value.open) viewerDialog.value.showModal() })
}
function closeViewer() {
  viewerDialog.value?.close()
}
function downloadViewerImage() {
  if (viewerMessage.value) void downloadAttachment(viewerMessage.value)
}
function pickFile() {
  if (!chat.value || transferBusy.value || transferTask.value) return
  if (desktop) void startAttachment('file')
  else fileInput.value?.click()
}
function pickFolder() {
  if (!desktop || !chat.value || transferBusy.value || transferTask.value) return
  void startAttachment('folder')
}
function pickImage() {
  if (!chat.value || transferBusy.value || transferTask.value) return
  imageInput.value?.click()
}
function pickSaved() {
  if (!desktop) savedInput.value?.click()
}
function chooseFile(event: Event) {
  const input = event.target as HTMLInputElement, file = input.files?.[0]
  input.value = ''
  if (file) void startAttachment(file)
}
function chooseSaved(event: Event) {
  const input = event.target as HTMLInputElement, file = input.files?.[0]
  input.value = ''
  if (file && lastDownload.value) void receiveTransfer(lastDownload.value, file)
}
function chooseImage(event: Event) {
  const input = event.target as HTMLInputElement, file = input.files?.[0]
  input.value = ''
  if (!file) return
  imageError.value = ''
  if (!file.type.startsWith('image/')) {
    imageError.value = '请选择图片文件（JPG、PNG、GIF、WebP 等）'
    return
  }
  if (file.size > webLimit) {
    imageError.value = '图片传输最多 20 MiB，较大文件请使用「文件」按钮或桌面端'
    return
  }
  if (!file.size) {
    imageError.value = '图片内容为空，无法预览'
    return
  }
  dropImageDraft()
  imageDraft.value = { file, url: URL.createObjectURL(file) }
}
async function startAttachment(source: File | 'file' | 'folder') {
  const room = chat.value
  if (!room || transferBusy.value || transferTask.value) return
  const meta: ChatTarget = { chat: room.id, content: drafts[room.id] ?? '', client_msg_id: messageId() }
  const recipient = room.type === 'direct' ? peer.value?.id : room.id
  if (!recipient) return
  const selected = source instanceof File ? source : undefined
  const folder = source === 'folder'
  const submitted = (desktop && !selected) || folder
    ? sendTransfer(recipient, undefined, folder, meta)
    : selected ? sendTransfer(recipient, selected, false, meta) : Promise.resolve(false)
  if (await submitted && drafts[room.id] === meta.content) drafts[room.id] = ''
}
async function sendImageDraft() {
  const pending = imageDraft.value, room = chat.value
  if (!pending || !room || transferBusy.value || transferTask.value) return
  const content = drafts[room.id] ?? '', file = pending.file
  dropImageDraft()
  if (await sendImage(room.id, content, file, messageId()) && drafts[room.id] === content) drafts[room.id] = ''
}
async function downloadAttachment(message: Message) {
  if (!message.attachment || transferBusy.value || transferTask.value) return
  try {
    const item = await api<Transfer>(`messages/${message.id}/transfer`)
    lastDownload.value = { id: item.id, file_id: item.file_id, name: item.name, size: item.size,
      server_sha256: item.server_sha256, folder: item.folder }
    await receiveTransfer(lastDownload.value)
  } catch (e) {
    warning.value = e instanceof Error ? e.message : '附件下载失败'
  }
}
onBeforeUnmount(() => {
  dropImageDraft()
  for (const url of Object.values(imageUrls)) URL.revokeObjectURL(url)
})
function send() {
  const id = selected.value, content = drafts[id]
  if (!content?.trim()) return
  if (!transferTask.value && !transferBusy.value ||
      ['校验通过', '已保存', '附件已发送'].some(prefix => transferPhase.value.startsWith(prefix))) transferPhase.value = ''
  const item = reactive({ conversation_id: id, content, client_msg_id: messageId(), error: '' })
  pending.value.push(item)
  drafts[id] = ''
  editor.value?.focus()
  bottom()
  submit(item)
}
async function submit(item: Pending) {
  item.error = ''
  const { conversation_id, content, client_msg_id } = item
  try {
    record('send', item)
    receive(await api<Message>(path(conversation_id), 'POST', { content, client_msg_id }))
  } catch (e) { item.error = describe(e) }
}
function show(title: typeof mode.value) {
  mode.value = title
  keyword.value = groupName.value = issue.value = ''
  matches.value = []; chosen.value = []; searched.value = false
  modal.value?.showModal()
}
async function act(fn: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  issue.value = warning.value = ''
  try { await fn() }
  catch (e) { if (modal.value?.open) issue.value = describe(e); else warning.value = describe(e) }
  finally { busy.value = false }
}
function search() {
  act(async () => {
    matches.value = await api<Person[]>(`users?q=${encodeURIComponent(keyword.value.trim())}`)
    searched.value = true
  })
}
function invite(person: Person) {
  act(async () => {
    await api('friends/requests', 'POST', { to_user_id: person.id })
    notify({ kind: 'success', title: '好友申请已发送', text: `已向 ${person.username} 发送好友申请` })
    await refresh()
  })
}
function reply(id: number, action: string) {
  act(async () => {
    await api(`friends/requests/${id}/${action}`, 'POST')
    const done = action === 'accept' ? '已同意好友申请' : action === 'reject' ? '已拒绝好友申请' : '已撤回好友申请'
    notify({ kind: 'success', title: done })
    await refresh()
  })
}
function start(friend?: Person) {
  act(async () => {
    const adding = !friend && mode.value === '群成员'
    const url = adding ? `conversations/${selected.value}/members` : 'conversations'
    const body = friend ? { type: 'direct', member_ids: [friend.id] } : { type: 'group', name: groupName.value, member_ids: chosen.value }
    const room = await api<Chat>(url, 'POST', body)
    if (!friend) notify({ kind: 'success', title: adding ? '群成员已添加' : '群聊已创建', text: adding ? `已更新群聊「${room.name}」` : `群聊「${room.name}」已创建` })
    generation++
    chats.value = [room, ...chats.value.filter(c => c.id !== room.id)]
    modal.value?.close()
    filter.value = ''
    open(room.id)
    refresh()
  })
}
</script>

<template>
  <section class="chat" :class="{ reading: chat }">
    <aside>
      <header><h2>消息</h2><button class="plain" @click="show('添加好友')">＋ 好友</button><button class="plain" @click="show('新建群聊')">新建群聊</button></header>
      <nav><button :class="{ active: !contacts }" @click="contacts = false">会话 · {{ chats.length }}</button><button :class="{ active: contacts }" @click="contacts = true">通讯录 <em v-if="inbox.length">{{ inbox.length }}</em></button></nav>
      <div class="list">
        <p v-if="loading">正在同步…</p>
        <template v-else-if="contacts">
          <h4 v-if="requests.length">好友申请</h4>
          <div v-for="r in requests" :key="r.id" class="row">
            <template v-if="r.to_user.id === me?.id"><strong>{{ r.from_user.username }}</strong><button class="plain" :disabled="busy" @click="reply(r.id, 'reject')">拒绝</button><button :disabled="busy" @click="reply(r.id, 'accept')">同意</button></template>
            <template v-else><strong>{{ r.to_user.username }}</strong><small>待回应</small><button class="plain" :disabled="busy" @click="reply(r.id, 'cancel')">撤回</button></template>
          </div>
          <h4>好友 · {{ friends.length }}</h4>
          <button v-for="f in friends" :key="f.id" class="entry" :disabled="busy" @click="start(f)"><i>{{ Array.from(f.username)[0] }}</i><strong>{{ f.username }}</strong><small class="friend-presence"><b class="presence-dot" :class="f.status || 'offline'"></b>{{ presenceText(f) }} →</small></button>
          <p v-if="!friends.length">添加好友后，即可发起单聊或群聊。</p>
        </template>
        <template v-else>
          <input v-if="chats.length" v-model="filter" type="search" aria-label="筛选会话" placeholder="查找会话" />
          <button v-for="c in visible" :key="c.id" class="entry" :class="{ current: c.id === selected }" @click="open(c.id)">
            <i :class="{ group: c.type === 'group' }">{{ c.type === 'group' ? '#' : Array.from(c.name)[0] }}</i>
            <strong>{{ c.name }}<small>{{ c.type === 'group' ? `${c.members.length} 人群聊` : '单聊' }} · {{ c.latest_seq }} 条消息</small></strong>
            <em v-if="pending.some(p => p.conversation_id === c.id)">待确认</em><em v-else-if="c.latest_seq > last(c.id) && selected !== c.id">新</em>
          </button>
          <p v-if="!visible.length">{{ chats.length ? '没有匹配的会话' : '还没有会话。先添加好友，或从通讯录开始聊天。' }}</p>
          <button v-if="!chats.length" @click="friends.length ? contacts = true : show('添加好友')">{{ friends.length ? '打开通讯录' : '添加好友' }}</button>
        </template>
      </div>
      <button class="export plain" @click="download">导出本次消息时延记录 ↓</button>
    </aside>
    <article v-if="chat">
      <header><button class="back plain" @click="selected = 0">← 返回</button><strong>{{ chat.name }}</strong>
        <button v-if="chat.type === 'group'" class="plain" @click="show('群成员')">群成员 · {{ chat.members.length }}</button><small v-else class="direct-state"><b class="presence-dot" :class="peer?.status || 'offline'"></b>{{ presenceText(peer) }}</small>
      </header>
      <div ref="stream" class="stream" role="log" aria-label="消息历史">
        <button v-if="messages[0]?.seq > 1" class="plain more" :disabled="older" @click="history">{{ older ? '加载中…' : '↑ 更早的消息' }}</button>
        <p v-if="!messages.length">{{ pulling.has(selected) ? '同步历史消息…' : '暂无消息' }}</p>
        <div v-for="m in messages" :key="m.seq" class="message" :class="{ mine: m.sender_id === me?.id }">
          <small>{{ chat.members.find(u => u.id === m.sender_id)?.username ?? m.sender_id }}　{{ time.format(new Date(m.created_at)) }}　#{{ m.seq }}</small>
          <div v-if="m.attachment" class="bubble attachment-bubble">
            <template v-if="m.attachment.image">
              <button type="button" class="chat-image" :aria-label="`预览图片 ${m.attachment.name}`" @click="openImagePreview(m)">
                <img v-if="imageUrls[m.id]" :src="imageUrls[m.id]" :alt="`图片：${m.attachment.name}`">
                <span v-else>{{ imageErrors[m.id] ? '图片预览失败，点击重试' : '图片加载中…' }}</span>
              </button>
            </template>
            <div v-else class="file-card">
              <span class="file-kind" aria-hidden="true">{{ m.attachment.folder ? '文件夹' : '文件' }}</span>
              <span class="file-copy"><strong>{{ m.attachment.name }}</strong><small>{{ m.attachment.folder ? '文件夹' : size(m.attachment.size) }} · 摘要一致</small></span>
              <template v-if="m.sender_id !== me?.id">
                <small v-if="!desktop && (m.attachment.folder || m.attachment.size > webLimit)">请用桌面端接收</small>
                <button v-else type="button" :disabled="transferBusy || !!transferTask" @click="downloadAttachment(m)">{{ m.attachment.folder ? '保存文件夹' : '下载' }}</button>
              </template>
            </div>
            <p v-if="m.content" class="caption">{{ m.content }}</p>
            <div v-if="m.attachment.image && m.sender_id !== me?.id" class="image-actions">
              <small v-if="!desktop && m.attachment.size > webLimit">请用桌面端保存</small>
              <button v-else type="button" :disabled="transferBusy || !!transferTask" @click="downloadAttachment(m)">保存图片</button>
            </div>
          </div>
          <div v-else class="bubble">{{ m.content }}</div>
        </div>
        <div v-for="item in unsent" :key="item.client_msg_id" class="message mine pending"><div class="bubble">{{ item.content }}</div>
          <small v-if="item.error">未确认 · {{ item.error }} <button @click="submit(item)">重试</button></small><small v-else>发送中…</small>
        </div>
      </div>
      <form class="compose" @submit.prevent="send">
        <div v-if="imageDraft" class="image-draft" role="group" aria-label="待发送图片">
          <button type="button" class="draft-thumb" :aria-label="`预览待发送图片 ${imageDraft.file.name}`" @click="showDraftPreview">
            <img :src="imageDraft.url" :alt="`待发送图片预览：${imageDraft.file.name}`">
          </button>
          <div class="draft-copy"><strong>{{ imageDraft.file.name }}</strong><small>{{ size(imageDraft.file.size) }} · 点击图片可放大预览</small></div>
          <button type="button" class="plain" @click="dropImageDraft">取消</button>
          <button type="button" :disabled="transferBusy || !!transferTask" @click="sendImageDraft">发送图片</button>
        </div>
        <div v-if="transferVisible" class="transfer-panel" role="status" aria-live="polite">
          <div class="transfer-top">
            <strong>{{ transferTask ? transferTask.name : transferError ? '附件传输失败' : '附件传输' }}</strong>
            <span v-if="transferTask">{{ transferPercent }}%</span>
          </div>
          <progress v-if="transferTask" aria-label="附件传输进度" :value="transferTask.offset" :max="transferTask.size || 1" />
          <div v-if="transferPhase" class="transfer-phase">{{ transferPhase }}</div>
          <p v-if="transferError" class="transfer-error" role="alert">{{ transferError }}</p>
          <small v-if="transferTask">{{ transferTask.offset.toLocaleString() }} / {{ transferTask.size.toLocaleString() }} B</small>
          <div v-if="(transferTask && !transferBusy) || (!desktop && lastDownload && transferPhase.includes('待验证'))" class="transfer-actions">
            <button v-if="transferTask && !transferBusy" type="button" class="plain" @click="resumeTransfer">继续</button>
            <button v-if="!desktop && lastDownload && transferPhase.includes('待验证')" type="button" class="plain" @click="pickSaved">重选已保存文件复核</button>
            <button v-if="transferTask && !transferBusy" type="button" class="plain" @click="discardTransfer">移除任务</button>
          </div>
        </div>
        <p v-if="imageError" class="attach-error" role="alert">{{ imageError }}</p>
        <textarea ref="editor" v-model="drafts[selected]" maxlength="4000" rows="2" aria-label="消息正文" placeholder="输入消息…" @keydown.enter.exact="e => { if (!e.isComposing) { e.preventDefault(); send() } }"></textarea>
        <footer class="compose-footer">
          <div class="attach-tools" role="group" aria-label="添加附件">
            <button type="button" class="attach" :disabled="transferBusy || !!transferTask" :title="desktop ? '发送文件，支持进度与续传' : '发送文件（20 MiB 内）'" @click="pickFile">
              <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 2.5h6l4 4v11H5zM11 2.5v4h4M7.5 11h5M7.5 14h5"/></svg>文件
            </button>
            <button type="button" class="attach" :disabled="transferBusy || !!transferTask || !desktop" :title="desktop ? '发送文件夹，支持进度与续传' : '文件夹传输请使用桌面端'" @click="pickFolder">
              <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M2.5 6.5h5l1.7 2h8.3v8h-15z"/></svg>文件夹
            </button>
            <button type="button" class="attach" :disabled="transferBusy || !!transferTask" title="发送图片（20 MiB 内，发送前可预览）" @click="pickImage">
              <svg viewBox="0 0 20 20" aria-hidden="true"><rect x="2.5" y="3.5" width="15" height="13" rx="2"/><circle cx="7.5" cy="8" r="1.5"/><path d="m4 14 4-4 3 3 2-2 3 3"/></svg>图片
            </button>
          </div>
          <div class="send-controls"><small>Enter 发送 · Shift + Enter 换行</small><button :disabled="!drafts[selected]?.trim()">发送 ↗</button></div>
        </footer>
        <input ref="fileInput" type="file" hidden @change="chooseFile">
        <input ref="imageInput" type="file" accept="image/*" hidden @change="chooseImage">
        <input ref="savedInput" type="file" hidden @change="chooseSaved">
      </form>
    </article>
    <article v-else class="empty">
      <svg width="196" height="96" viewBox="0 0 196 96" fill="none" stroke="currentColor" aria-hidden="true"><path d="M12 48H54L69 16L92 80L111 33L124 48H184" stroke-width="2"/><path d="M12 21V75M184 21V75M98 0V96" stroke-dasharray="2 5" opacity=".5"/><circle cx="12" cy="48" r="5" fill="currentColor"/><circle cx="184" cy="48" r="5" fill="currentColor"/></svg>
      <h2>实验室通信</h2><p>选择一段会话，或邀请同伴开始交流。</p>
      <button @click="show('添加好友')">添加好友</button>
    </article>
    <div v-if="warning" class="warning" role="alert">{{ warning }} <button class="plain" @click="refresh">重新同步</button></div>
    <dialog ref="modal" aria-labelledby="chat-dialog-title">
      <header><h3 id="chat-dialog-title">{{ mode }}</h3><button class="plain" aria-label="关闭" @click="modal?.close()">关闭 ×</button></header>
      <template v-if="mode === '添加好友'">
        <form class="row" @submit.prevent="search"><input v-model="keyword" aria-label="用户名" placeholder="输入用户名" maxlength="150" required /><button :disabled="busy || !keyword.trim()">搜索</button></form>
        <p v-if="searched && !matches.length">未找到其他用户</p>
        <div v-for="p in matches" :key="p.id" class="row"><strong>{{ p.username }}</strong>
          <small v-if="friends.some(f => f.id === p.id)">已是好友</small>
          <small v-else-if="inbox.some(r => r.from_user.id === p.id)">请在通讯录回应</small>
          <small v-else-if="requests.some(r => r.to_user.id === p.id)">已申请</small>
          <button v-else :disabled="busy" @click="invite(p)">发送申请</button>
        </div>
      </template>
      <template v-else>
        <template v-if="mode === '群成员'"><p v-for="p in chat?.members" :key="p.id">{{ p.username }} {{ p.id === chat?.owner_id ? '· 群主' : '' }}</p></template>
        <form v-if="mode === '新建群聊' || chat?.owner_id === me?.id" @submit.prevent="start()">
          <input v-if="mode === '新建群聊'" v-model="groupName" required maxlength="64" placeholder="群聊名称" aria-label="群聊名称" />
          <h4>{{ mode === '新建群聊' ? '至少选择两位好友' : '添加好友入群' }} · 已选 {{ chosen.length }}</h4>
          <p v-if="!choices.length">没有可选好友</p>
          <label v-for="p in choices" :key="p.id"><input v-model="chosen" type="checkbox" :value="p.id" /> {{ p.username }}</label>
          <p>新成员可查看全部历史消息。</p>
          <button :disabled="busy || (mode === '新建群聊' ? !groupName.trim() || chosen.length < 2 : !chosen.length)">{{ mode === '新建群聊' ? '创建群聊' : '确认添加' }}</button>
        </form>
      </template>
      <p v-if="issue" role="alert">{{ issue }}</p>
    </dialog>
    <dialog ref="viewerDialog" class="image-dialog" aria-labelledby="image-viewer-title" @close="viewer = null" @click.self="closeViewer">
      <header><h3 id="image-viewer-title">{{ viewer?.name || '图片预览' }}</h3><button type="button" class="plain" aria-label="关闭图片预览" @click="closeViewer">关闭 ×</button></header>
      <img v-if="viewer" :src="viewer.url" :alt="`图片预览：${viewer.name}`">
      <footer v-if="viewerMessage && viewerMessage.sender_id !== me?.id" class="viewer-actions">
        <small>{{ size(viewerMessage.attachment?.size || 0) }}</small>
        <button type="button" :disabled="transferBusy || !!transferTask" @click="downloadViewerImage">保存图片</button>
      </footer>
    </dialog>
  </section>
</template>

<style scoped>
.chat { position: relative; container-type: inline-size; display: flex; height: 100%; width: 100%; min-height: 0; color: var(--ink); background: var(--paper); overflow: hidden; font-size: 14px; }
aside, article { display: flex; flex-direction: column; min-width: 0; min-height: 0; }
aside { width: clamp(268px, 29%, 348px); border-right: 1px solid var(--line); background: #fffefa99; }
article { flex: 1; }
header, nav, footer, .row, .entry, label { display: flex; align-items: center; gap: 9px; }
header { min-height: 72px; padding: 0 20px; border-bottom: 1px solid var(--line); }
h2, h3, strong { margin: 0; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: left; }
h2 { font-size: 21px; letter-spacing: .04em; }
h4 { color: var(--muted); margin: 18px 0 6px; font-size: 12px; }
small, p { color: var(--muted); font-size: 12px; line-height: 1.7; overflow-wrap: anywhere; }
p { font-size: 14px; }
button { cursor: pointer; border: 0; border-radius: 7px; padding: 9px 15px; color: white; background: var(--accent); font-size: 13px; white-space: nowrap; }
button:hover:not(:disabled) { filter: brightness(.92); }
button:disabled { cursor: default; opacity: .55; }
button.plain, nav button, button.entry { background: transparent; color: var(--ink); padding: 8px 4px; }
button.plain { color: var(--accent); }
button.plain:hover:not(:disabled), nav button:hover, button.entry:hover:not(:disabled) { background: #e8eee9; }
nav { margin: 10px 16px; gap: 20px; }
nav button { color: var(--muted); border-radius: 0; border-bottom: 2px solid transparent; }
nav .active { color: var(--accent); border-color: currentColor; font-weight: bold; }
.list, .stream { flex: 1; overflow-y: auto; min-height: 0; padding: 0 16px 16px; }
input:not([type=checkbox]), textarea { width: 100%; min-width: 0; background: #fffefa; color: var(--ink); font: inherit; border: 1px solid var(--line); border-radius: 7px; padding: 10px 12px; }
input[type=search] { margin-bottom: 12px; }
button.entry { width: 100%; padding: 12px 10px; gap: 12px; }
.entry small { display: block; font-weight: normal; }
.friend-presence{display:inline-flex!important;align-items:center;gap:5px;white-space:nowrap;flex:none}.direct-state{display:inline-flex;align-items:center!important;gap:5px;white-space:nowrap}.presence-dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#9baaa2}.presence-dot.online{background:#33946b}.presence-dot.custom{background:#3e80bd}.presence-dot.offline{background:#c5a886}
button.current { background: #e2ede5; }
i { display: grid; place-items: center; font: 600 17px Georgia, serif; background: #e4ebe6; color: var(--accent); width: 38px; height: 38px; border-radius: 50%; }
i.group { border-radius: 9px; color: #8c582b; background: #f2e5cd; }
em { font: 12px sans-serif; color: #994827; background: #f8e2d5; padding: 3px 6px; border-radius: 6px; }
button.export { color: var(--muted); margin: 8px; font-size: 12px; }
.stream { padding: 16px clamp(16px, 4%, 52px); overflow-anchor: none; }
.stream p { text-align: center; }
.more { display: block; margin: auto; }
.message { display: flex; flex-direction: column; align-items: flex-start; margin: 12px 0 18px; gap: 4px; }
.message > .bubble { max-width: 80%; white-space: pre-wrap; overflow-wrap: anywhere; border: 1px solid var(--line); background: #fffefa; border-radius: 2px 12px 12px; padding: 10px 14px; font-size: 15px; line-height: 1.65; }
.mine { align-items: flex-end; }
.mine > .bubble { background: #dfeee4; border-color: #ccdfd2; border-radius: 12px 2px 12px 12px; }
.pending > .bubble { opacity: .7; border-style: dashed; }
.attachment-bubble { width: min(320px, 80%); max-width: 80%; padding: 8px !important; white-space: normal !important; }
.chat-image { display: block; width: 100%; min-height: 110px; padding: 0; border: 0; border-radius: 8px; overflow: hidden; background: #dce6df; color: var(--muted); cursor: zoom-in; }
.chat-image:hover:not(:disabled) { filter: none; }
.chat-image img { display: block; width: 100%; max-height: 260px; object-fit: cover; }
.chat-image span { display: grid; place-items: center; min-height: 130px; padding: 12px; font-size: 12px; }
.file-card { display: flex; align-items: center; gap: 9px; min-width: 230px; padding: 2px; }
.file-kind { flex: none; padding: 6px 7px; border-radius: 6px; background: #e8f0ea; color: var(--accent); font-size: 11px; }
.file-copy { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.file-copy strong { overflow: visible; white-space: normal; overflow-wrap: anywhere; text-overflow: clip; font-size: 14px; }
.file-copy small { display: block; }
.file-card button, .image-actions button { flex: none; padding: 5px 9px; border: 0; background: var(--accent); color: white; font-size: 12px; }
.bubble .caption { margin: 8px 5px 2px; color: var(--ink); font-size: 15px; line-height: 1.6; text-align: left; white-space: pre-wrap; overflow-wrap: anywhere; }
.image-actions { display: flex; align-items: center; justify-content: flex-end; gap: 8px; padding: 5px 3px 1px; }
.compose { background: #fffefa; border-radius: 12px; border: 1px solid var(--line); margin: 0 20px 20px; padding: 12px 14px; }
.compose:focus-within { border-color: var(--accent); }
textarea { display: block; resize: none; border: 0; font-size: 16px; padding: 2px; outline: none; }
footer { justify-content: space-between; margin-top: 8px; }
.compose-footer { align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; }
.attach-tools { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
.attach-tools button.attach { display: inline-flex; align-items: center; gap: 4px; padding: 5px 8px; border: 1px solid var(--line); border-radius: 6px; background: transparent; color: var(--accent); font-size: 12px; filter: none; }
.attach-tools button.attach:hover:not(:disabled) { background: #e8eee9; filter: none; }
.attach svg { flex: none; width: 14px; height: 14px; fill: none; stroke: currentColor; stroke-width: 1.4; stroke-linecap: round; stroke-linejoin: round; }
.send-controls { display: flex; align-items: center; gap: 9px; margin-left: auto; }
.send-controls small { white-space: nowrap; }
.image-draft { display: flex; align-items: center; gap: 9px; margin-bottom: 9px; padding: 8px; border: 1px solid var(--line); border-radius: 9px; background: #f3f7f1; }
.draft-thumb { flex: none; width: 56px; height: 56px; padding: 0; border: 0; border-radius: 6px; overflow: hidden; background: #dce6df; cursor: zoom-in; }
.draft-thumb:hover:not(:disabled) { filter: none; }
.draft-thumb img { display: block; width: 100%; height: 100%; object-fit: cover; }
.draft-copy { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.draft-copy strong { overflow: visible; white-space: normal; overflow-wrap: anywhere; text-overflow: clip; font-size: 13px; }
.image-draft > button:not(.draft-thumb) { flex: none; padding: 6px 10px; font-size: 12px; }
.transfer-panel { margin-bottom: 9px; padding: 9px 11px; border-left: 3px solid var(--accent); border-radius: 0 8px 8px 0; background: #eff6ee; }
.transfer-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.transfer-top strong { font-size: 13px; white-space: normal; overflow-wrap: anywhere; }
.transfer-top span { flex: none; color: var(--accent); font: 600 12px Consolas, monospace; }
.transfer-panel progress { display: block; width: 100%; height: 8px; margin: 7px 0 5px; accent-color: var(--accent); }
.transfer-phase { color: var(--ink); font-size: 12px; overflow-wrap: anywhere; }
.transfer-error, .attach-error { margin: 0; color: #913c1a; font-size: 12px; line-height: 1.6; }
.attach-error { margin-bottom: 7px; }
.transfer-panel > small { display: block; margin-top: 3px; font-family: Consolas, monospace; }
.transfer-actions { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 4px; }
.transfer-actions button { padding: 4px 7px; font-size: 12px; }
.empty { align-items: center; justify-content: center; background-image: radial-gradient(#32524617 1px, transparent 1px); background-size: 18px 18px; }
.empty h2 { flex: none; font-size: 24px; margin-top: 18px; }
.empty svg { color: var(--accent); }
.empty p { margin: 8px 0 24px; }
.warning { position: absolute; z-index: 1; top: 72px; left: 50%; transform: translateX(-50%); width: max-content; max-width: 95%; border-radius: 8px; background: #f9ecd7; color: #803518; padding: 4px 12px; overflow-wrap: anywhere; }
dialog { width: min(400px, 94vw); border: 1px solid var(--line); background: var(--paper); color: var(--ink); border-radius: 16px; padding: 0 20px 22px; max-height: 80dvh; }
dialog::backdrop { background: #102f2955; }
dialog header { padding: 0; margin-bottom: 16px; }
dialog.image-dialog { width: min(760px, 94vw); padding: 16px 20px 18px; max-height: 92dvh; overflow: auto; }
.image-dialog header { gap: 12px; margin-bottom: 10px; }
.image-dialog > img { display: block; max-width: 100%; max-height: 68dvh; margin: 0 auto; border-radius: 8px; object-fit: contain; background: #102b24; }
.viewer-actions { justify-content: flex-end; gap: 10px; margin-top: 12px; }
.viewer-actions small { margin-right: auto; }
.row { padding: 8px 0; }
label { padding: 10px 0; cursor: pointer; overflow-wrap: anywhere; }
input[type=checkbox] { width: 17px; height: 17px; accent-color: var(--accent); }
[role=alert] { color: #913c1a; }
.back { display: none; }
@container (max-width: 660px) {
  aside { width: 100%; border: none; }
  .reading aside, article.empty { display: none; }
  .back { display: block; }
  .compose { margin: 0 10px 10px; padding: 10px; }
  header { min-height: 56px; padding: 0 12px; }
  .message > .bubble { max-width: 92%; }
  .attachment-bubble { width: min(320px, 92%); max-width: 92%; }
  .compose-footer { align-items: center; justify-content: space-between; }
  .attach-tools { width: 100%; }
  .send-controls { width: 100%; justify-content: flex-end; }
  .attach-tools button.attach { padding: 6px 9px; }
  .viewer-actions { justify-content: flex-end; }
  footer small { display: none; }
  footer { justify-content: end; }
}
</style>
