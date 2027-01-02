<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onMounted, onUnmounted, ref, shallowRef } from 'vue'
import { api, me, onEvent } from './api'
import Library from './Library.vue'
import { advance, type Operation, type Revision, type Sheet } from './collab/sheet'
import { useNotifications } from './notifications'
import ThemeLoader from './theme/ThemeLoader.vue'

type Person = { id: number; username: string; pending?: boolean }
const Studio = defineAsyncComponent(() => import('./docs/Studio.vue'))
const types = {rich:'富文本文档', markdown:'Markdown', map:'思维导图'}
type Doc = {id:string; title:string; kind:keyof typeof types; created_by?:number; creator?:string}
type SheetEntry = Pick<Sheet, 'id' | 'title'> & {created_by:number}
type Space = { id: string; name: string; owner_id: number; members: Person[]; sheets: SheetEntry[]; documents:Doc[] }
type Directory = { spaces: Space[]; invites: { id: string; name: string; owner: string }[] }
type Participants = { sheet_id: string; version: number; users: Person[] }
type Page = { items: Revision[]; revision: number; has_more: boolean; next_cursor: number }
const directory = ref<Directory>({ spaces: [], invites: [] })
const spaceId = ref(''), space = computed(() => directory.value.spaces.find(s => s.id === spaceId.value))
const owner = computed(() => space.value?.owner_id === me.value?.id)
const sheet = shallowRef<Sheet>(), people = ref<Person[]>([]), author = ref('')
const selectedSheet = computed(() => space.value?.sheets.find(s => s.id === sheet.value?.id))
const { pushNotice: notify } = useNotifications()
function removeSheet(item: SheetEntry) {
  if (!confirm(`永久删除「${item.title}」及全部历史版本？所有成员的未保存修改也会丢失。`)) return
  void action(async () => {
    await api(`sheets/${item.id}`, 'DELETE')
    if (sheet.value?.id === item.id) leave()
    await list()
    notify({ kind: 'success', title: '表格已删除', text: item.title })
  })
}
const error = ref(''), offline = ref(false), busy = ref(false), saving = ref(false)
const name = ref(''), title = ref(''), username = ref('')
const section = ref<'sheet'|'docs'|'resources'>('sheet')
const opened = ref<Doc>(), kind = ref<Doc['kind']>('rich')
const defaultTitle = () => `未命名${types[kind.value]}`
const docTitle = ref(defaultTitle())
function selectKind(next: Doc['kind']) {
  const automatic = !docTitle.value || Object.values(types).some(label => docTitle.value === `未命名${label}`)
  kind.value = next
  if (automatic) docTitle.value = defaultTitle()
}
function createDoc() {
  void action(async () => {
    const id=spaceId.value
    const title=docTitle.value.trim() || defaultTitle()
    const doc=await api<Doc>(`spaces/${id}/documents`, 'POST', {title,kind:kind.value})
    docTitle.value=defaultTitle()
    if (id===spaceId.value) opened.value=doc
    await list()
    notify({ kind: 'success', title: '文档已创建', text: title })
  })
}
function removeDoc(doc: Doc) {
  if (!confirm(`删除「${doc.title}」？所有成员将无法访问，历史版本一并删除，无法撤销。`)) return
  void action(async () => {
    await api(`spaces/${spaceId.value}/documents/${doc.id}`, 'DELETE')
    if (opened.value?.id === doc.id) opened.value = undefined
    await list()
    notify({ kind: 'success', title: '文档已删除', text: doc.title })
  })
}
const library = ref<InstanceType<typeof Library>>()
function switchSpace(id:string) {
  if (id !== spaceId.value && library.value?.canLeave() === false) return
  spaceId.value=id
  username.value=title.value=''
}
const row = ref(1), col = ref(1), input = ref<HTMLInputElement>()
const cell = computed(() => `${row.value}:${col.value}`)
const current = computed(() => sheet.value?.cells[cell.value] ?? '')
const draft = ref<string>(), pending = shallowRef<{ op_id: string; ops: Operation[] }>()
const dirty = computed(() => draft.value !== undefined || !!pending.value)
const status = computed(() => saving.value ? '同步中' : pending.value ? '待重试' : dirty.value ? '未保存' : '已保存')
const label = (i: number) => (i >= 26 ? 'A' : '') + String.fromCharCode(65 + i % 26)
const address = computed(() => sheet.value && label(sheet.value.columns.indexOf(col.value)) + (sheet.value.rows.indexOf(row.value) + 1))
let alive = true, ticket = 0, generation = 0, connection = '', presenceVersion = -1
let syncing = false, again = false, timer: number

function leave() {
  generation++
  if (sheet.value) void api(`sheets/${sheet.value.id}/presence`, 'DELETE', { connection_id: connection }).catch(() => {})
  sheet.value = undefined
  people.value = []
  author.value = ''
  draft.value = pending.value = undefined
  saving.value = offline.value = false
}
function back() {
  if (saving.value || (dirty.value && !confirm('离开将放弃未确认的本地修改，确定离开？'))) return
  leave()
  error.value = ''
}
function fail(e: unknown) {
  error.value = e instanceof Error ? e.message : '请求失败，请稍后重试'
}
const describe = (e: unknown) => e instanceof Error ? e.message : '请求失败，请稍后重试'
async function action(work: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try { await work() } catch (e) { fail(e) } finally { busy.value = false }
}
async function list(preferred?: string) {
  const id = ++ticket
  const knownInvites = new Set(directory.value.invites.map(invite => invite.id))
  const result = await api<Directory>('spaces')
  if (id !== ticket || !alive) return
  directory.value = result
  for (const invite of result.invites) {
    if (!knownInvites.has(invite.id)) notify({ id: `space-invite:${invite.id}`, kind: 'invite', title: '新的协作邀请', text: `${invite.owner} 邀请你加入协作空间「${invite.name}」` })
  }
  if (sheet.value && space.value && !selectedSheet.value) {
    closeHistory()
    leave()
    error.value = '表格已被创建者删除。'
  }
  if (opened.value && space.value && !space.value.documents.some(d => d.id === opened.value?.id)) {
    opened.value = undefined
    error.value = '文档已被创建者删除。'
  }
  if ((sheet.value || opened.value) && !space.value) {
    opened.value=undefined
    leave()
    error.value = '你已不在此协作空间内。'
  }
  if (preferred || !space.value) spaceId.value = preferred || result.spaces[0]?.id || ''
}
function createSpace() {
  if (library.value?.canLeave() === false) return
  void action(async () => {
    const label = name.value
    const created = await api<{ id: string }>('spaces', 'POST', { name: name.value })
    name.value = ''
    await list(created.id)
    notify({ kind: 'success', title: '协作空间已创建', text: label })
  })
}
function membership(path: string, method = 'POST', select?: string, done = '') {
  if (select && library.value?.canLeave() === false) return
  void action(async () => {
    await api(`spaces/${path}`, method, { username: username.value })
    username.value = ''
    await list(select)
    if (done) notify({ kind: 'success', title: done })
  })
}
function inviteMember() {
  membership(`${spaceId.value}/members`, 'POST', undefined, '邀请已发送')
}
function acceptInvite(invite: Directory['invites'][number]) {
  membership(`${invite.id}/accept`, 'POST', invite.id, `已加入协作空间「${invite.name}」`)
}
function remove(member: Person) {
  if (confirm(`确定${member.pending ? '撤销邀请' : '移除成员'}「${member.username}」？`)) {
    membership(`${spaceId.value}/members/${member.id}`, 'DELETE', undefined, member.pending ? '邀请已撤销' : `已移除成员「${member.username}」`)
  }
}
async function open(id: string) {
  const gen = ++generation
  const value = await api<Sheet>(`sheets/${id}`)
  if (!alive || generation !== gen || !space.value?.sheets.some(s => s.id === id)) return
  if (!crypto.randomUUID) throw new Error('请在受信任的 HTTPS 环境中打开表格')
  connection = crypto.randomUUID()
  presenceVersion = -1
  sheet.value = value
  row.value = value.rows[0]
  col.value = value.columns[0]
  void beat()
  void sync()
}
function createSheet() {
  void action(async () => {
    const label = title.value
    const made = await api<{ id: string }>(`spaces/${spaceId.value}/sheets`, 'POST', { title: title.value })
    title.value = ''
    await list()
    await open(made.id)
    notify({ kind: 'success', title: '表格已创建', text: label })
  })
}
function presence(data: Participants) {
  if (data.sheet_id !== sheet.value?.id || data.version < presenceVersion) return
  people.value = data.users
  presenceVersion = data.version
}
async function beat() {
  const gen = generation
  if (!sheet.value) return
  try {
    const data = await api<Participants>(`sheets/${sheet.value.id}/presence`, 'POST', { connection_id: connection })
    if (gen === generation) presence(data)
  } catch {
    if (gen === generation) offline.value = true
  }
}
function replace(next: Sheet) {
  if (!next.rows.includes(row.value) || !next.columns.includes(col.value)) {
    if (dirty.value) error.value = '所选行或列已被删除，修改不能写入其他位置。'
    draft.value = undefined
    if (!next.rows.includes(row.value)) row.value = next.rows[0]
    if (!next.columns.includes(col.value)) col.value = next.columns[0]
  }
  sheet.value = next
}
function receive(data: Revision) {
  if (!sheet.value || data.sheet_id !== sheet.value.id || data.revision <= sheet.value.revision) return true
  const next = advance(sheet.value, data)
  if (!next) return false
  const received = Date.now()
  replace(next)
  if (pending.value?.op_id === data.op_id && me.value?.id === data.actor_id) {
    draft.value = pending.value = undefined
    error.value = ''
  }
  void nextTick(() => console.info('sheet.applied', JSON.stringify({ sheet_id: next.id, op_id: data.op_id,
    revision: next.revision, committed_at: data.committed_at, received_ms: received, rendered_ms: Date.now() })))
  author.value = space.value?.members.find(m => m.id === data.actor_id)?.username || `成员 ${data.actor_id}`
  return true
}
// A gap is a hint to pull, never permission to jump the local cursor.
async function sync() {
  if (!sheet.value) return
  if (syncing) { again = true; return }
  syncing = true
  const gen = generation, path = `sheets/${sheet.value.id}`
  try {
    do {
      again = false
      const page = await api<Page>(`${path}/revisions?after_rev=${sheet.value.revision}`)
      if (gen !== generation) return
      if (!page.items.every(receive) || (!page.items.length && page.revision > sheet.value.revision)) {
        const next = await api<Sheet>(path)
        if (gen !== generation) return
        if (next.revision >= sheet.value.revision) replace(next)
        again = true
      } else if (page.has_more) again = true
      offline.value = false
    } while (again)
  } catch {
    if (gen === generation) offline.value = true
  } finally {
    syncing = false
    if (again && gen !== generation) void sync()
  }
}
async function save(op?: Operation) {
  if (!sheet.value || saving.value) return false
  if (!crypto.randomUUID) { error.value = '请在受信任的 HTTPS 环境中编辑表格'; return false }
  if (!pending.value) {
    const target = { row_id: row.value, col_id: col.value }
    if (!op && draft.value === undefined) return true
    const value = draft.value
    const edit: Operation = value ? { type: 'set_cell', ...target, value } : { type: 'clear_cell', ...target }
    pending.value = { op_id: crypto.randomUUID(), ops: [op ?? edit] }
  }
  const gen = generation
  saving.value = true
  error.value = ''
  try {
    console.info('sheet.submit', JSON.stringify({ sheet_id: sheet.value.id, op_id: pending.value.op_id, sent_ms: Date.now() }))
    const data = await api<Revision>(`sheets/${sheet.value.id}/operations`, 'POST', pending.value)
    if (gen !== generation) return false
    draft.value = pending.value = undefined
    if (!receive(data)) void sync()
    return true
  } catch (e) {
    if (gen !== generation) return false
    if (!pending.value) return true // WebSocket confirmed before the HTTP response was lost.
    fail(e)
    const code = (e as { status?: number }).status
    if (code && code >= 400 && code < 500) pending.value = undefined
    void sync()
    return false
  } finally {
    if (gen === generation) saving.value = false
  }
}
async function choose(r: number, c: number) {
  if (saving.value || (dirty.value && !(await save()))) return
  if (!sheet.value?.rows.includes(r) || !sheet.value.columns.includes(c)) return
  row.value = r
  col.value = c
  await nextTick()
  input.value?.select()
}
function structure(axis: 'row' | 'column', remove = false) {
  if (remove && !confirm('整行或整列数据将一起移除，确定删除？')) return
  if (remove) void save(axis === 'row' ? { type: 'delete_row', row_id: row.value } : { type: 'delete_column', col_id: col.value })
  else void save({ type: axis === 'row' ? 'insert_row' : 'insert_column', after_id: axis === 'row' ? row.value : col.value })
}
function discard() {
  if (pending.value && !confirm('请求可能已提交，放弃重试并以服务器为准？')) return
  pending.value = draft.value = undefined
  error.value = ''
  void sync()
}
// ---- Sheet history versions ----
const historyDialog = ref<HTMLDialogElement>()
const historyOpen = ref(false), versions = ref<Revision[]>([]), vBusy = ref(false), vError = ref('')
const snapshot = shallowRef<Sheet>()
const newest = computed(() => [...versions.value].reverse())
const vTime = new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
const actorName = (id: number) => space.value?.members.find(m => m.id === id)?.username || `成员 ${id}`
const opLabels: Record<string, string> = { set_cell: '填写单元格', clear_cell: '清空单元格', insert_row: '插行', delete_row: '删行', insert_column: '插列', delete_column: '删列' }
function opSummary(rev: Revision) {
  const labels = rev.ops.map(op => op.type === 'restore' ? `恢复自 R${op.to_revision}` : opLabels[op.type] || op.type)
  const text = labels.join('、')
  return text.length > 60 ? text.slice(0, 60) + '…' : text
}
async function openHistory() {
  if (!sheet.value) return
  historyOpen.value = true
  versions.value = []
  vError.value = ''
  snapshot.value = undefined
  await nextTick()
  historyDialog.value?.showModal()
  await loadVersions()
}
function closeHistory() {
  historyDialog.value?.close()
}
async function loadVersions() {
  if (!sheet.value || vBusy.value) return
  vBusy.value = true
  const id = sheet.value.id
  try {
    let cursor = 0
    for (let page = 0; page < 10; page++) {
      const result = await api<Page>(`sheets/${id}/revisions?after_rev=${cursor}&limit=50`)
      if (!sheet.value || sheet.value.id !== id) return
      versions.value.push(...result.items)
      cursor = result.next_cursor
      if (!result.has_more) break
    }
  } catch (e) { vError.value = describe(e) }
  finally { vBusy.value = false }
}
async function viewVersion(rev: Revision) {
  if (!sheet.value || vBusy.value) return
  vBusy.value = true
  vError.value = ''
  try {
    snapshot.value = await api<Sheet>(`sheets/${sheet.value.id}/snapshot?revision=${rev.revision}`)
  } catch (e) { vError.value = describe(e) }
  finally { vBusy.value = false }
}
async function restoreVersion(rev: { revision: number }) {
  if (!sheet.value || vBusy.value) return
  if (!confirm(`恢复到 R${rev.revision}？将生成一个新修订并同步给所有成员。`)) return
  vBusy.value = true
  vError.value = ''
  try {
    await api(`sheets/${sheet.value.id}/restore`, 'POST', { revision: rev.revision })
    closeHistory()
    void sync()
    notify({ kind: 'success', title: '表格历史版本已恢复', text: `${sheet.value.title} · R${rev.revision}` })
  } catch (e) { vError.value = describe(e) }
  finally { vBusy.value = false }
}
function refresh() {
  void list().catch(fail)
  void sync()
  void beat()
}
onEvent((type, data) => {
  if (type === 'sync') refresh()
  if (type === 'space.changed') void list().catch(fail)
  if (type === 'sheet.presence.snapshot') presence(data)
  if (type === 'sheet.revised' && !receive(data)) void sync()
  if (type === 'document.deleted') {
    if (opened.value?.id === data.id) { opened.value = undefined; error.value = '文档已被创建者删除。' }
    void list().catch(fail)
  }
})
function warn(event: BeforeUnloadEvent) {
  if (dirty.value) event.preventDefault()
}
onMounted(() => {
  void action(() => list())
  timer = window.setInterval(beat, 12000)
  window.addEventListener('beforeunload', warn)
})
onUnmounted(() => {
  alive = false
  leave()
  clearInterval(timer)
  window.removeEventListener('beforeunload', warn)
})
</script>

<template>
  <section class="collab">
    <div v-if="error" class="notice" role="alert">{{ error }} <button @click="error = ''">关闭</button></div>
    <div v-show="!sheet && !opened" class="directory">
      <aside>
        <small>LAB / WORKSPACES</small>
        <h2>协作空间</h2>
        <form @submit.prevent="createSpace">
          <input v-model.trim="name" aria-label="新空间名称" placeholder="新空间名称" maxlength="80" required>
          <button :disabled="busy || !name" class="primary">创建</button>
        </form>
        <section v-for="invite in directory.invites" :key="invite.id" class="invite">
          <strong>{{ invite.name }}</strong><p>{{ invite.owner }} 邀请你协作</p>
          <button :disabled="busy" @click="acceptInvite(invite)">接受邀请</button>
        </section>
        <nav aria-label="我的空间">
          <button v-for="(s,i) in directory.spaces" :key="s.id" :aria-current="s.id === spaceId" :disabled="busy" @click="switchSpace(s.id)">
            <small>{{ String(i + 1).padStart(2, '0') }}</small><span>{{ s.name }}</span><b>{{ s.sheets.length + s.documents.length }}</b>
          </button>
        </nav>
      </aside>
      <article v-if="space">
        <small>SPACE / {{ owner ? '所有者' : '编辑成员' }}</small>
        <h2>{{ space.name }}</h2>
        <div class="sections" aria-label="空间内容">
          <button :aria-pressed="section==='sheet'" @click="section='sheet'">在线表格</button>
          <button :aria-pressed="section==='docs'" @click="section='docs'">文档与导图</button>
          <button :aria-pressed="section==='resources'" @click="section='resources'">共享资源</button>
        </div>
        <Library v-show="section==='resources'" ref="library" :key="space.id" :space="space.id" />
        <template v-if="section==='docs'">
          <div class="kinds">
            <button v-for="(label,k) in types" :key="k" :aria-pressed="kind===k" @click="selectKind(k)">
              <b>{{ k==='rich'?'Aa':k==='markdown'?'M↓':'⑂' }}</b>{{ label }}
            </button>
          </div>
          <form @submit.prevent="createDoc">
            <input aria-label="文档标题" v-model.trim="docTitle" maxlength="80" :placeholder="`输入${types[kind]}标题`">
            <button class="primary" :disabled="busy">新建{{ types[kind] }}</button>
          </form>
          <p v-if="!space.documents.length">新建后，空间成员可以同时编辑，变更自动保存。</p>
          <div class="file-row" v-for="doc in space.documents" :key="doc.id">
            <button class="file" :disabled="busy" @click="opened=doc">
              <small>{{ types[doc.kind] }}</small><span>{{ doc.title }}</span><small>{{ doc.creator ? doc.creator + ' · ' : '' }}打开 ↗</small>
            </button>
            <button v-if="doc.created_by === me?.id" class="danger doc-del" :disabled="busy" title="仅创建者可删除" @click="removeDoc(doc)">删除</button>
          </div>
        </template>
        <template v-if="section==='sheet'">
        <form @submit.prevent="createSheet">
          <input v-model.trim="title" aria-label="表格标题" placeholder="例如：实验采样记录" maxlength="80" required>
          <button class="primary" :disabled="busy || !title">新建表格</button>
        </form>
        <p v-if="!space.sheets.length">还没有表格。创建后，空间内的成员都能填写。</p>
        <div v-for="item in space.sheets" :key="item.id" class="file-row">
          <button class="file" :disabled="busy" @click="action(() => open(item.id))">
          <i aria-hidden="true"></i><span>{{ item.title }}</span><small>打开 ↗</small>
          </button>
          <button v-if="item.created_by === me?.id" class="danger doc-del" :disabled="busy" @click="removeSheet(item)">删除</button>
        </div>
        </template>
        <h3>空间成员</h3>
        <form v-if="owner" @submit.prevent="inviteMember">
          <input v-model.trim="username" aria-label="邀请用户名" placeholder="输入已注册用户名" maxlength="150" required>
          <button :disabled="busy || !username">发送邀请</button>
        </form>
        <div v-for="m in space.members" :key="m.id" class="person">
          <span>{{ m.username }}{{ me?.id === m.id ? '（我）' : '' }}</span>
          <small>{{ m.id === space.owner_id ? '所有者' : m.pending ? '待确认' : '可编辑' }}</small>
          <button v-if="owner && m.id !== space.owner_id" class="danger" :disabled="busy" @click="remove(m)">{{ m.pending ? '撤销邀请' : '移除' }}</button>
        </div>
      </article>
      <article v-else class="empty">
        <div v-if="busy" class="empty-loader"><ThemeLoader compact label="正在读取协作空间…" /></div>
        <i v-else aria-hidden="true"></i>
        <h2>{{ busy ? '正在读取…' : '一起记录实验数据' }}</h2>
        <p>新建空间，邀请组员加入；也可以接受已有的空间邀请。</p>
      </article>
    </div>
    <Studio v-if="opened && space" :key="opened.id" :space="space.id" :item="opened" @close="opened=undefined" />
    <div v-if="sheet" class="editor">
      <header>
        <button @click="back" :disabled="saving">← 空间</button>
        <h2>{{ sheet.title }}</h2>
        <button @click="openHistory">历史版本</button>
        <button v-if="selectedSheet && selectedSheet.created_by === me?.id" class="danger" :disabled="busy || saving" @click="removeSheet(selectedSheet)">删除</button>
        <small role="status">R{{ sheet.revision }} · {{ status }}</small>
      </header>
      <div class="presence">
        <strong>参与者 {{ people.length }}</strong>
        <span v-for="person in people" :key="person.id">{{ person.username }}{{ person.id === me?.id ? '（我）' : '' }}</span>
        <small v-if="author">最近编辑：{{ author }}</small>
      </div>
      <div v-if="offline" class="notice" role="status">连接中断，表格和参与者可能不是最新状态。<button @click="refresh">重新连接</button></div>
      <div class="tools">
        <button :disabled="dirty" @click="structure('row')">下方插行</button>
        <button :disabled="dirty" @click="structure('column')">右侧插列</button>
        <button class="danger" :disabled="dirty || sheet.rows.length === 1" @click="structure('row', true)">删行</button>
        <button class="danger" :disabled="dirty || sheet.columns.length === 1" @click="structure('column', true)">删列</button>
      </div>
      <form class="formula" @submit.prevent="save()">
        <label for="sheet-input">{{ address }}</label>
        <input id="sheet-input" ref="input" :value="draft ?? current" :disabled="saving || !!pending" maxlength="1000" placeholder="输入后回车保存" @input="draft = ($event.target as HTMLInputElement).value" @keydown.esc="discard">
        <button v-if="dirty" type="button" :disabled="saving" @click="discard">放弃</button>
        <button v-else type="button" :disabled="!current" @click="draft = ''; save()">清空</button>
        <button class="primary" :disabled="!dirty || saving">{{ pending && !saving ? '重试' : '保存' }}</button>
      </form>
      <div class="grid">
        <table :aria-label="sheet.title">
          <thead><tr><th></th><th v-for="(c, j) in sheet.columns" :key="c" scope="col" :class="{active:c === col}">{{ label(j) }}</th></tr></thead>
          <tbody><tr v-for="(r, i) in sheet.rows" :key="r">
            <th scope="row" :class="{active:r === row}">{{ i + 1 }}</th>
            <td v-for="(c,j) in sheet.columns" :key="c">
              <button :aria-label="`${label(j)}${i + 1} ${sheet.cells[`${r}:${c}`] ?? ''}`" :aria-pressed="row === r && col === c" @click="choose(r,c)">{{ row === r && col === c && draft !== undefined ? draft : sheet.cells[`${r}:${c}`] }}</button>
            </td>
          </tr></tbody>
        </table>
      </div>
      <footer>{{ sheet.rows.length }} 行 × {{ sheet.columns.length }} 列 · 换格自动保存 · 同格以服务端最后提交为准</footer>
    </div>
    <dialog v-if="historyOpen" ref="historyDialog" class="history" aria-labelledby="sheet-history-title" @close="historyOpen = false; snapshot = undefined">
      <header>
        <h3 id="sheet-history-title">历史版本 · {{ sheet?.title }}</h3>
        <button aria-label="关闭" @click="closeHistory()">关闭 ×</button>
      </header>
      <p v-if="vError" role="alert">{{ vError }}</p>
      <template v-if="!snapshot">
        <p class="hint">恢复会以所选快照生成一个新修订并同步给所有成员；当前修订不可恢复。</p>
        <div class="vlist">
          <div v-if="vBusy && !versions.length" class="history-loading"><ThemeLoader compact label="正在读取修订记录…" /></div>
          <div v-for="rev in newest" :key="rev.revision" class="vrow">
            <strong>R{{ rev.revision }}</strong>
            <span>{{ actorName(rev.actor_id) }} · {{ vTime.format(new Date(rev.committed_at)) }}</span>
            <small>{{ opSummary(rev) }}</small>
            <button :disabled="vBusy" @click="viewVersion(rev)">查看</button>
            <button :disabled="vBusy || rev.revision === sheet?.revision" @click="restoreVersion(rev)">恢复</button>
          </div>
          <p v-if="!versions.length && !vBusy">还没有修订记录。</p>
        </div>
      </template>
      <template v-else>
        <p class="hint">R{{ snapshot.revision }} 快照（只读） <button @click="snapshot = undefined">← 返回列表</button></p>
        <div class="vgrid">
          <table :aria-label="`R${snapshot.revision} 快照`">
            <thead><tr><th></th><th v-for="(c, j) in snapshot.columns" :key="c" scope="col">{{ label(j) }}</th></tr></thead>
            <tbody><tr v-for="(r, i) in snapshot.rows" :key="r">
              <th scope="row">{{ i + 1 }}</th>
              <td v-for="c in snapshot.columns" :key="c">{{ snapshot.cells[`${r}:${c}`] }}</td>
            </tr></tbody>
          </table>
        </div>
        <footer><button class="primary" :disabled="vBusy || snapshot.revision === sheet?.revision" @click="snapshot && restoreVersion(snapshot)">恢复此版本</button></footer>
      </template>
    </dialog>
  </section>
</template>

<style scoped>
.collab { height: 100%; width: 100%; min-width: 0; display: flex; flex-direction: column; overflow: hidden; color: var(--ink); background: transparent; container-type: inline-size; }
.directory { flex: 1; min-height: 0; display: grid; grid-template-columns: clamp(250px, 27%, 350px) minmax(0, 1fr); }
.directory > aside { background: var(--panel-alt); border-right: 1px solid var(--line); }
.directory > article, .editor { background: var(--panel); }
.sections { display: flex; gap: 6px; margin-bottom: 20px; overflow: auto; border-bottom: 1px solid var(--line); }
.sections button { border: none; border-bottom: 2px solid transparent; border-radius: 0; background: transparent; color: var(--muted); }
.sections button:not(:disabled):hover { border-color: transparent; background: transparent; color: var(--ink); }
.sections [aria-pressed=true] { border-bottom-color: currentColor; color: var(--accent); font-weight: 700; }
.kinds { display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 14px; }
.kinds button { display: grid; flex: 1; gap: 9px; min-width: 108px; padding: 14px; border: 1px solid var(--line); border-radius: 13px; background: var(--paper-soft); color: var(--ink); text-align: left; font-size: 13px; }
.kinds button:not(:disabled):hover { border-color: var(--line-strong); background: var(--accent-softer); }
.kinds b { color: var(--accent); font: 600 21px/1 var(--font-display); }
.kinds [aria-pressed=true] { border-color: var(--accent); background: var(--accent-soft); box-shadow: inset 0 0 0 1px var(--accent); }
aside, article { min-width: 0; padding: clamp(18px, 3cqw, 40px); overflow: auto; overflow-wrap: anywhere; }
aside { padding-inline: 20px; }
h2, h3, p { margin: 0; color: inherit; }
h2 { margin: 8px 0 26px; color: var(--ink-strong); font: 600 clamp(24px, 3cqw, 32px)/1.3 var(--font-display); letter-spacing: .05em; }
h3 { margin: 32px 0 14px; color: var(--ink-strong); font-size: 15px; font-weight: 600; letter-spacing: .04em; }
small, footer, p { color: var(--muted); font-size: 13px; }
small, footer, .formula label, th { font-family: var(--font-mono); font-variant-numeric: tabular-nums; }
small { letter-spacing: .03em; }
aside > small, .directory > article > small { color: var(--accent); letter-spacing: .13em; }
form, header, .tools, .presence, .person, .file, nav button, .notice { display: flex; align-items: center; gap: 10px; }
form { max-width: 540px; margin-bottom: 18px; }
input, span, header h2 { min-width: 0; flex: 1; }
input { padding: 10px 12px; border: 1px solid var(--line); border-radius: 9px; background: var(--input-bg); color: var(--ink); }
input:focus { border-color: var(--accent); outline: none; box-shadow: 0 0 0 3px var(--accent-glow); }
button { padding: 9px 13px; border: 1px solid var(--line); border-radius: 9px; background: var(--input-bg); color: var(--ink); font-size: 13.5px; white-space: nowrap; transition: background-color .18s ease, border-color .18s ease, color .18s ease; }
button:not(:disabled):hover { border-color: var(--line-strong); background: var(--hover-bg); color: var(--ink); }
button:disabled { cursor: not-allowed; opacity: .46; }
.primary, nav button[aria-current=true] { border-color: transparent; background: var(--accent); color: var(--accent-contrast); font-weight: 600; }
.primary:not(:disabled):hover, nav button[aria-current=true]:not(:disabled):hover { border-color: transparent; background: var(--accent-strong); color: var(--accent-contrast); }
.danger { color: var(--danger); }
nav button, .file { width: 100%; padding: 13px 12px; border-color: transparent; background: transparent; color: var(--ink); text-align: left; white-space: normal; }
nav button { margin-top: 5px; border-radius: 11px; }
nav small, nav b { color: inherit; font-weight: 400; opacity: .72; }
.file-row { display: flex; align-items: center; gap: 6px; border-bottom: 1px solid var(--line); }
.file-row .file { flex: 1; min-width: 0; overflow-wrap: anywhere; border-bottom: none; }
.doc-del { flex: none; padding: 8px 10px; font-size: 13px; }
dialog.history { width: min(760px, 94vw); max-height: 86dvh; padding: 20px 22px; border: 1px solid var(--line); border-radius: 18px; background: var(--paper); color: var(--ink); box-shadow: var(--shadow-lg); }
dialog.history::backdrop { background: rgba(3, 16, 30, .56); backdrop-filter: blur(4px); }
.history h3 { flex: 1; min-width: 0; margin: 0; overflow: hidden; color: var(--ink-strong); font: 600 17px/1.4 var(--font-display); letter-spacing: .04em; text-overflow: ellipsis; white-space: nowrap; }
.history .hint { margin: 8px 0; color: var(--muted); font-size: 12px; line-height: 1.65; }
.history [role=alert] { padding: 7px 10px; border: 1px solid var(--warn-line); border-radius: 8px; background: var(--warn-soft); color: var(--warn); font-size: 13px; }
.vlist { max-height: 48dvh; overflow: auto; }
.history-loading { display: flex; justify-content: center; padding: 24px 10px; }
.vrow { display: flex; align-items: center; gap: 10px; padding: 10px 4px; border-bottom: 1px solid var(--line-soft); font-size: 13px; }
.vrow strong { flex: none; min-width: 3.5em; font-family: var(--font-mono); color: var(--ink-strong); }
.vrow span { flex: none; color: var(--muted); }
.vrow small { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.vrow button { flex: none; padding: 6px 10px; font-size: 13px; }
.vgrid { max-height: 46dvh; overflow: auto; border: 1px solid var(--line); border-radius: 10px; }
.vgrid table { width: 100%; border-spacing: 0; font-size: 13px; }
.vgrid th, .vgrid td { height: 34px; padding: 6px 10px; border: solid var(--line); border-width: 0 1px 1px 0; }
.vgrid th { background: var(--panel-alt); color: var(--muted); font-weight: 500; }
.vgrid td { min-width: 100px; max-width: 180px; overflow: hidden; text-overflow: ellipsis; white-space: pre; }
.history footer { display: flex; justify-content: flex-end; margin-top: 12px; }
.invite, .notice { margin: 8px 0; padding: 12px 14px; border: 1px solid var(--warn-line); border-radius: 11px; background: var(--warn-soft); color: var(--warn); }
.notice { margin: 0; justify-content: space-between; overflow-wrap: anywhere; }
.invite p { margin: 8px 0; color: var(--warn); }
.file, .person { padding-block: 13px; border-radius: 0; border-bottom: 1px solid var(--line); }
.file span { color: var(--ink-strong); font-weight: 600; }
.directory i, .empty i { display: block; flex: none; width: 28px; height: 24px; border: 2px solid var(--accent); border-radius: 4px; background: linear-gradient(var(--accent) 23%, transparent 23%), repeating-linear-gradient(to right, transparent 0 30%, var(--accent) 30% 34%), repeating-linear-gradient(transparent 0 30%, var(--accent) 30% 34%); }
.empty { display: grid; place-content: center; justify-items: center; text-align: center; background-color: var(--bg); background-image: var(--bg-pattern), var(--bg-image); background-size: var(--bg-size), auto, auto, auto; background-repeat: repeat, no-repeat, no-repeat; }
.empty i { margin: 0 auto 30px; transform: rotate(-8deg) scale(1.6); }
.empty-loader { display: grid; place-items: center; min-height: 64px; margin-bottom: 14px; }
.empty h2 { margin-bottom: 12px; }
.editor { flex: 1; min-height: 0; display: flex; flex-direction: column; gap: 12px; padding: 20px; }
.editor header { flex-wrap: wrap; }
.editor header h2 { flex: 1; min-width: 0; }
header h2 { margin: 0; overflow: hidden; color: var(--ink-strong); font: 600 20px/1.35 var(--font-display); letter-spacing: .04em; text-overflow: ellipsis; white-space: nowrap; }
.presence, .tools { flex-shrink: 0; overflow: auto; font-size: 13px; white-space: nowrap; }
.presence span { flex: none; padding-left: 7px; border-left: 2px solid color-mix(in srgb, var(--accent) 52%, transparent); color: var(--accent); }
.presence small { margin-left: auto; }
.formula { max-width: none; margin: 0; padding: 10px; border: 1px solid var(--line); border-radius: 12px; background: var(--paper-tint); }
.formula label { min-width: 3em; color: var(--accent); font-weight: 700; text-align: center; }
.grid { flex: 1; min-height: 0; overflow: auto; border: 1px solid var(--line); border-radius: 12px; background: var(--input-bg); }
table { width: 100%; border-spacing: 0; font-size: 14px; }
th, td { padding: 0; border: solid var(--line); border-width: 0 1px 1px 0; }
th { position: sticky; z-index: 1; height: 34px; background: var(--panel-alt); color: var(--muted); font-weight: 500; }
th:first-child { left: 0; min-width: 44px; }
thead th { top: 0; }
thead th:first-child { z-index: 2; }
th.active { background: var(--accent); color: var(--accent-contrast); }
td { min-width: 122px; max-width: 190px; }
td button { display: block; width: 100%; height: 38px; padding: 6px 10px; overflow: hidden; border: 0; border-radius: 0; background: transparent; color: var(--ink); text-align: left; text-overflow: ellipsis; white-space: pre; }
td button:not(:disabled):hover { background: var(--accent-softer); }
td button[aria-pressed=true] { background: var(--accent-soft); box-shadow: inset 0 0 0 2px var(--accent); }
@container (max-width: 680px) {
  .directory { display: block; overflow: auto; }
  aside, article { padding: 18px; border-right: none; overflow: visible; }
  aside { border-bottom: 1px solid var(--line); }
  nav { display: flex; gap: 5px; overflow: auto; }
  nav button { width: auto; padding: 10px; white-space: nowrap; }
  .file-row .file { flex-wrap: wrap; align-items: center; gap: 3px 8px; }
  .file-row .file > small:first-child { flex: 0 0 auto; order: 1; }
  .file-row .file > small:last-child { flex: 0 1 auto; order: 2; margin-left: auto; overflow: hidden; text-align: right; text-overflow: ellipsis; white-space: nowrap; }
  .file-row .file > span { flex: 1 1 100%; order: 3; line-height: 1.5; }
  .editor { padding: 10px; gap: 8px; }
  header h2 { font-size: 16px; }
  .tools, .formula, header { gap: 5px; }
  button { padding: 10px 8px; font-size: 13px; }
  .formula label { min-width: 2.4em; }
  footer { font-size: 11px; }
  td button { height: 44px; }
  .vrow { flex-wrap: wrap; }
  .vrow small { flex-basis: 100%; order: 5; }
}
@container (max-width: 540px) {
  .sections button, .kinds button { padding: 9px 6px; font-size: 13px; }
}
</style>
