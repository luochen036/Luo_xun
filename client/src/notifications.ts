import { computed, ref } from 'vue'
import { me, serverBase } from './api'

export type NoticeKind = 'announcement' | 'message' | 'invite' | 'success' | 'error' | 'info'
export type Notice = { id: string; kind: NoticeKind; title: string; text: string; time: number; read: boolean }
export type NoticeInput = { id?: string; kind?: NoticeKind; title: string; text?: string }

const KINDS: NoticeKind[] = ['announcement', 'message', 'invite', 'success', 'error', 'info']
const LIMIT = 200
const items = ref<Notice[]>([]), activeId = ref(''), mailboxOpen = ref(false)
let currentKey = '', serial = 0

const scope = () => me.value ? `${serverBase}|${me.value.id}` : ''
const storageKey = (key: string) => `lx-notices:${key}`

function persist() {
  if (!currentKey) return
  try { localStorage.setItem(storageKey(currentKey), JSON.stringify({ items: items.value, activeId: activeId.value })) } catch { /* storage unavailable */ }
}

function load() {
  const key = scope()
  if (key === currentKey) return
  currentKey = key
  items.value = []
  activeId.value = ''
  if (!key) return
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey(key)) || '[]')
    const raw = Array.isArray(saved) ? saved : Array.isArray(saved?.items) ? saved.items : []
    if (Array.isArray(raw)) {
      items.value = raw.filter((notice: any) =>
        notice && typeof notice.id === 'string' && typeof notice.title === 'string' &&
        typeof notice.text === 'string' && typeof notice.time === 'number' &&
        typeof notice.read === 'boolean' && KINDS.includes(notice.kind)
      ).slice(0, LIMIT)
    }
    const savedActive = Array.isArray(saved) ? items.value.find(notice => !notice.read)?.id : saved?.activeId
    activeId.value = items.value.some(notice => notice.id === savedActive && !notice.read) ? savedActive : ''
  } catch { /* ignore invalid history */ }
}

function syncNotifications() {
  load()
}

export function pushNotice(input: NoticeInput) {
  load()
  if (!currentKey) return null
  if (input.id) {
    const old = items.value.find(notice => notice.id === input.id)
    if (old) return old
  }
  const notice: Notice = {
    id: input.id || `event:${Date.now()}:${++serial}`,
    kind: input.kind || 'info',
    title: input.title,
    text: input.text || '',
    time: Date.now(),
    read: false,
  }
  items.value.unshift(notice)
  if (items.value.length > LIMIT) items.value.length = LIMIT
  activeId.value = notice.id
  persist()
  return notice
}

function dismissNotice(id = activeId.value) {
  load()
  const notice = items.value.find(item => item.id === id)
  if (!notice) return
  notice.read = true
  if (activeId.value === id) activeId.value = ''
  persist()
}

function markAllRead() {
  load()
  for (const notice of items.value) notice.read = true
  activeId.value = ''
  persist()
}

function openMailbox() { mailboxOpen.value = true }
function closeMailbox() { mailboxOpen.value = false }

const activeNotice = computed(() => items.value.find(notice => notice.id === activeId.value) || null)
const unreadCount = computed(() => items.value.filter(notice => !notice.read).length)

export function useNotifications() {
  return {
    items, activeNotice, unreadCount, mailboxOpen,
    pushNotice, dismissNotice, markAllRead, openMailbox, closeMailbox, syncNotifications,
  }
}
