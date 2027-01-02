<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { api, desktop, loadConfig, login, logout, me, restore, serverBase } from './api'
import { useNotifications } from './notifications'

type Sample = { t: number; cpu: number; memory: number; disk: number; online: number; db_ms: number; requests: number }
type Snapshot = {
  timestamp: string; epoch_ms: number
  system: { cpu_percent: number; cores: number; memory_percent: number; memory_total: number; memory_used: number; process_rss: number; process_threads: number; uptime_seconds: number; platform: string }
  disk: { total: number; used: number; free: number; percent: number }
  objects: { files: number; bytes: number }
  database: { ok: boolean; vendor: string; version: string; latency_ms: number | null; error?: string }
  counts: { users?: number; messages?: number; messages_today?: number; groups?: number; files?: number; storage_bytes?: number; transfers?: number; transfers_completed?: number; spaces?: number; sheets?: number; documents?: number; resources?: number }
  online: { online_users: number; ws_connections: number }
  requests: { total: number; errors: number; per_minute: number; avg_ms: number }
  app: { python: string; django: string; commit: string; started_at: string; worker: string }
  history?: Sample[]
}
type Settings = { site_name: string; announcement: string; registration_enabled: boolean; max_upload_mb: number }
type Audit = { id: number; actor: string; action: string; detail: Record<string, { from: unknown; to: unknown }>; created_at: string }

const root = ref<HTMLElement>()
const { pushNotice: notify } = useNotifications()
const checking = ref(true), busy = ref(false), issue = ref('')
const name = ref(''), password = ref(''), origin = ref(serverBase)
const isAdmin = computed(() => me.value?.role === 'admin')
const snapshot = ref<Snapshot | null>(null)
const history = ref<Sample[]>([])
const wsState = ref<'connecting' | 'live' | 'offline'>('offline')
const clock = ref(new Date())
const loadError = ref(''), fullscreen = ref(false)
const form = reactive<Settings>({ site_name: '洛讯', announcement: '', registration_enabled: true, max_upload_mb: 512 })
const saved = reactive<Settings>({ site_name: '洛讯', announcement: '', registration_enabled: true, max_upload_mb: 512 })
const audit = ref<Audit[]>([])
const saving = ref(false), saveErr = ref('')
const dirty = computed(() => form.site_name !== saved.site_name || form.announcement !== saved.announcement ||
  form.registration_enabled !== saved.registration_enabled || Number(form.max_upload_mb) !== saved.max_upload_mb)
let alive = true, monitoring = false, ws: WebSocket | undefined
let reconnectTimer = 0, pollTimer = 0, pingTimer = 0, clockTimer = 0, attempt = 0

function point(data: Snapshot): Sample {
  return {
    t: data.epoch_ms, cpu: data.system.cpu_percent, memory: data.system.memory_percent, disk: data.disk.percent,
    online: data.online.online_users, db_ms: data.database.latency_ms ?? 0, requests: data.requests.per_minute,
  }
}
function applyRest(data: Snapshot) {
  snapshot.value = data
  history.value = (data.history?.length ? data.history : [point(data)]).slice(-60)
}
function applyLive(data: Snapshot) {
  snapshot.value = data
  history.value = [...history.value, point(data)].slice(-60)
}
async function refreshOverview() {
  try { applyRest(await api<Snapshot>('admin/overview')); loadError.value = '' }
  catch (e: any) { loadError.value = e.message || '无法读取监控数据' }
}
async function refreshSettings() {
  const res = await api<{ settings: Settings; audit: Audit[] }>('admin/settings')
  Object.assign(saved, res.settings)
  Object.assign(form, res.settings)
  audit.value = res.audit
}
async function saveSettings() {
  if (saving.value) return
  saving.value = true; saveErr.value = ''
  try {
    const res = await api<{ settings: Settings; audit: Audit[]; changed: Record<string, unknown> }>('admin/settings', 'PUT', {
      site_name: form.site_name, announcement: form.announcement,
      registration_enabled: form.registration_enabled, max_upload_mb: Number(form.max_upload_mb),
    })
    Object.assign(saved, res.settings)
    Object.assign(form, res.settings)
    if (res.audit) audit.value = res.audit
    const changed = Object.keys(res.changed || {}).length
    notify({ kind: changed ? 'success' : 'info', title: changed ? '设置已保存并即时生效' : '没有需要保存的更改',
      text: changed ? '系统设置已更新并通知在线客户端' : '' })
  } catch (e: any) { saveErr.value = e.message || '保存失败' }
  finally { saving.value = false }
}

async function connect() {
  clearTimeout(reconnectTimer)
  if (!alive || !isAdmin.value || ws) return
  wsState.value = 'connecting'
  try {
    const { ticket } = await api<{ ticket: string }>('admin/ticket', 'POST')
    if (!alive || !isAdmin.value) return
    const socket = new WebSocket(serverBase.replace(/^http/, 'ws') + '/ws/admin')
    ws = socket
    socket.onopen = () => socket.send(JSON.stringify({ ticket }))
    socket.onmessage = event => {
      if (ws !== socket) return
      const msg = JSON.parse(event.data)
      if (msg.type === 'admin.hello') { attempt = 0; wsState.value = 'live'; applyLive(msg.data) }
      else if (msg.type === 'admin.metrics') { attempt = 0; wsState.value = 'live'; applyLive(msg.data) }
    }
    socket.onerror = () => { try { socket.close() } catch { /* closing */ } }
    socket.onclose = () => {
      if (ws === socket) ws = undefined
      if (!alive || !isAdmin.value) return
      wsState.value = 'offline'
      attempt = Math.min(attempt + 1, 5)
      reconnectTimer = window.setTimeout(connect, 800 * 2 ** attempt)
    }
    clearInterval(pingTimer)
    pingTimer = window.setInterval(() => { if (ws?.readyState === WebSocket.OPEN) ws.send('{"type":"ping"}') }, 15000)
  } catch {
    wsState.value = 'offline'
    if (alive && isAdmin.value) reconnectTimer = window.setTimeout(connect, 2500)
  }
}
function startMonitor() {
  if (monitoring || !isAdmin.value) return
  monitoring = true
  void refreshOverview()
  void refreshSettings().catch((e: any) => { loadError.value = e.message || '无法读取系统设置' })
  void connect()
  pollTimer = window.setInterval(() => {
    if (alive && isAdmin.value && wsState.value !== 'live') void refreshOverview()
  }, 5000)
}
function stopMonitor() {
  monitoring = false
  clearTimeout(reconnectTimer); clearInterval(pollTimer); clearInterval(pingTimer)
  if (ws) { const socket = ws; ws = undefined; socket.close() }
  wsState.value = 'offline'; snapshot.value = null; history.value = []
  loadError.value = ''; saveErr.value = ''; saving.value = false; attempt = 0
}
async function submit() {
  if (busy.value) return
  busy.value = true; issue.value = ''
  try {
    await loadConfig()
    await login(origin.value, name.value.trim(), password.value, false)
    password.value = ''
    if (me.value?.role !== 'admin') {
      await logout()
      issue.value = '该账号没有管理员权限，请使用管理员账号登录'
      return
    }
    startMonitor()
  } catch (e: any) {
    issue.value = e instanceof TypeError ? '连接失败，请检查服务地址、网络和证书' : e.message
  } finally { busy.value = false }
}
async function signOut() {
  stopMonitor()
  if (me.value) await logout()
  name.value = password.value = ''; issue.value = ''
}
async function toggleFullscreen() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await root.value?.requestFullscreen()
  } catch { /* browser refused fullscreen */ }
}
function onFullscreen() { fullscreen.value = !!document.fullscreenElement }

const num = (n?: number) => n === undefined || n === null ? '—' : n.toLocaleString('zh-CN')
const pad = (n: number) => String(n).padStart(2, '0')
function fmtUptime(seconds = 0) {
  const d = Math.floor(seconds / 86400), h = Math.floor(seconds % 86400 / 3600), m = Math.floor(seconds % 3600 / 60), s = seconds % 60
  return d ? `${d} 天 ${h} 时 ${m} 分` : h ? `${h} 时 ${m} 分 ${s} 秒` : `${m} 分 ${s} 秒`
}
function fmtBytes(n = 0) {
  if (n < 1024) return `${n} B`
  if (n < 1048576) return `${(n / 1024).toFixed(1)} KiB`
  if (n < 1073741824) return `${(n / 1048576).toFixed(1)} MiB`
  return `${(n / 1073741824).toFixed(2)} GiB`
}
const clockText = computed(() => {
  const c = clock.value
  return `${c.getFullYear()}-${pad(c.getMonth() + 1)}-${pad(c.getDate())} ${pad(c.getHours())}:${pad(c.getMinutes())}:${pad(c.getSeconds())}`
})
const updatedText = computed(() => {
  const t = snapshot.value ? new Date(snapshot.value.timestamp) : null
  return t ? new Intl.DateTimeFormat('zh-CN', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' }).format(t) : '—'
})
const health = computed(() => {
  if (!snapshot.value) return { cls: 'wait', label: '等待采样' }
  if (!snapshot.value.database.ok) return { cls: 'bad', label: '数据库连接异常' }
  if (wsState.value === 'live') return { cls: 'ok', label: '运行正常' }
  return { cls: 'warn', label: '实时连接重连中' }
})
const clamp = (v: number) => Math.max(0, Math.min(1, v))
function trend(key: keyof Sample, max: number) {
  const points = history.value
  if (!points.length) return ''
  const offset = 60 - points.length
  return points.map((p, i) => `${((offset + i) * 10 + 5).toFixed(1)},${(165 - clamp(Number(p[key]) / (max || 1)) * 150).toFixed(1)}`).join(' ')
}
const maxDb = computed(() => Math.max(10, Math.ceil(Math.max(0, ...history.value.map(p => p.db_ms)) * 1.2)))
const maxReq = computed(() => Math.max(10, Math.ceil(Math.max(0, ...history.value.map(p => p.requests)) * 1.2)))

const keyLabels: Record<string, string> = { site_name: '站点名称', announcement: '系统公告', registration_enabled: '开放注册', max_upload_mb: '上传上限' }
function showValue(key: string, value: unknown) {
  if (key === 'registration_enabled') return value ? '开启' : '关闭'
  if (key === 'announcement') return value ? `「${value}」` : '（空）'
  if (key === 'max_upload_mb') return `${value} MiB`
  return String(value ?? '')
}
function auditLines(entry: Audit) {
  if (entry.action === 'settings.update' && entry.detail && typeof entry.detail === 'object') {
    return Object.entries(entry.detail).map(([key, change]) => `${keyLabels[key] || key}：${showValue(key, change?.from)} → ${showValue(key, change?.to)}`)
  }
  return [JSON.stringify(entry.detail)]
}
const when = (iso: string) => new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }).format(new Date(iso))

onMounted(async () => {
  clock.value = new Date()
  clockTimer = window.setInterval(() => { clock.value = new Date() }, 1000)
  document.addEventListener('fullscreenchange', onFullscreen)
  void loadConfig()
  try { await restore() } catch (e: any) { if (e.status !== 401) issue.value = '无法恢复会话，请检查服务地址后登录' }
  finally { checking.value = false }
  if (isAdmin.value) startMonitor()
})
onUnmounted(() => {
  alive = false
  stopMonitor()
  clearInterval(clockTimer)
  document.removeEventListener('fullscreenchange', onFullscreen)
})
</script>

<template>
  <div v-if="!isAdmin" class="admin-gate">
    <div class="gate-card">
      <div class="gate-brand"><span class="brand-mark">LX</span><div><b>洛讯 · 运营控制台</b><small>LUOXUN · ADMINISTRATION</small></div></div>
      <p v-if="checking" class="gate-tip">正在验证会话…</p>
      <form v-else-if="!me" @submit.prevent="submit">
        <h1>管理员登录</h1>
        <p class="gate-tip">独立入口，仅授予管理员账号访问。访问 <a href="#/">普通工作台</a></p>
        <label v-if="desktop">服务地址<input v-model.trim="origin" type="url" autocomplete="url" required placeholder="https://服务器地址"></label>
        <label>管理员用户名<input v-model.trim="name" autocomplete="username" maxlength="32" required aria-label="管理员用户名" placeholder="输入管理员用户名"></label>
        <label>密码<input v-model="password" type="password" autocomplete="current-password" minlength="8" maxlength="128" required aria-label="管理员密码" placeholder="至少 8 个字符"></label>
        <p v-if="issue" role="alert" class="gate-error">{{ issue }}</p>
        <button class="enter" :disabled="busy">{{ busy ? '正在验证…' : '进入控制台' }}</button>
      </form>
      <div v-else class="gate-denied">
        <h1>需要管理员权限</h1>
        <p v-if="issue" role="alert" class="gate-error">{{ issue }}</p>
        <p class="gate-tip">当前登录账号 <b>{{ me.username }}</b> 不是管理员。请返回普通工作台，或退出后使用管理员账号登录。</p>
        <div class="gate-actions"><a href="#/" class="enter">返回工作台</a><button class="ghost" :disabled="busy" @click="signOut">退出当前账号</button></div>
      </div>
    </div>
    <p class="gate-foot">系统运行监控 · 数据大屏 · 系统设置</p>
  </div>

  <div v-else ref="root" class="admin-console">
    <header class="console-head">
      <div class="console-brand">
        <span class="brand-mark">LX</span>
        <div><strong>洛讯 <small>运营控制台</small></strong><p>LUOXUN · ADMIN CONSOLE</p></div>
      </div>
      <div class="head-meta">
        <span class="live-badge" :class="wsState" role="status">{{ wsState === 'live' ? '实时监测中' : wsState === 'connecting' ? '正在连接…' : '实时连接重连中' }}</span>
        <span class="head-clock">{{ clockText }}</span>
        <button class="ghost" :title="fullscreen ? '退出全屏' : '全屏展示'" @click="toggleFullscreen">{{ fullscreen ? '退出全屏' : '全屏显示' }}</button>
        <a class="ghost" href="#/">返回工作台</a>
        <button class="ghost" @click="signOut">退出</button>
      </div>
    </header>
    <div v-if="loadError" class="console-alert" role="alert">{{ loadError }} <button @click="refreshOverview">重试</button></div>

    <section class="kpis" aria-label="核心指标">
      <div class="kpi kpi-online"><span class="kpi-icon">◉</span><div><small>当前在线用户</small><b data-kpi="online">{{ num(snapshot?.online.online_users) }}</b><p>WebSocket 连接 {{ num(snapshot?.online.ws_connections) }} 个</p></div></div>
      <div class="kpi"><span class="kpi-icon">◈</span><div><small>注册账号</small><b data-kpi="users">{{ num(snapshot?.counts.users) }}</b><p>群聊 {{ num(snapshot?.counts.groups) }} 个</p></div></div>
      <div class="kpi"><span class="kpi-icon">✉</span><div><small>今日消息</small><b data-kpi="messages_today">{{ num(snapshot?.counts.messages_today) }}</b><p>历史累计 {{ num(snapshot?.counts.messages) }} 条</p></div></div>
      <div class="kpi"><span class="kpi-icon">⇅</span><div><small>完成文件传输</small><b data-kpi="transfers_completed">{{ num(snapshot?.counts.transfers_completed) }}</b><p>传输任务共 {{ num(snapshot?.counts.transfers) }} 个</p></div></div>
      <div class="kpi"><span class="kpi-icon">▤</span><div><small>已保存文件</small><b data-kpi="files">{{ num(snapshot?.counts.files) }}</b><p>对象目录 {{ fmtBytes(snapshot?.objects.bytes) }}</p></div></div>
      <div class="kpi"><span class="kpi-icon">⌘</span><div><small>协作空间</small><b data-kpi="spaces">{{ num(snapshot?.counts.spaces) }}</b><p>表格 {{ num(snapshot?.counts.sheets) }} · 文档 {{ num(snapshot?.counts.documents) }} · 资源 {{ num(snapshot?.counts.resources) }}</p></div></div>
    </section>

    <div class="console-grid">
      <main class="main-col">
        <section class="panel charts" aria-label="运行趋势">
          <div class="panel-head"><h2>运行趋势</h2><small>最近 2 分钟 · 每 2 秒采样 · 数据时间 {{ updatedText }}</small></div>
          <div class="chart chart-wide">
            <div class="chart-head"><span>CPU / 内存负载</span><div class="legend"><em class="cyan">CPU {{ snapshot?.system.cpu_percent ?? '—' }}%</em><em class="violet">内存 {{ snapshot?.system.memory_percent ?? '—' }}%</em></div></div>
            <svg viewBox="0 0 600 180" preserveAspectRatio="none" role="img" aria-label="CPU 与内存趋势">
              <g class="grid"><line x1="0" y1="15" x2="600" y2="15"/><line x1="0" y1="90" x2="600" y2="90"/><line x1="0" y1="165" x2="600" y2="165"/></g>
              <polyline class="line cpu" :points="trend('cpu', 100)" vector-effect="non-scaling-stroke"/>
              <polyline class="line mem" :points="trend('memory', 100)" vector-effect="non-scaling-stroke"/>
            </svg>
            <div class="axis"><span>2 分钟前</span><span>现在</span></div>
          </div>
          <div class="chart-row">
            <div class="chart">
              <div class="chart-head"><span>数据库响应延迟</span><b>{{ snapshot?.database.latency_ms ?? '—' }} ms</b></div>
              <svg viewBox="0 0 600 180" preserveAspectRatio="none" role="img" aria-label="数据库延迟趋势">
                <g class="grid"><line x1="0" y1="15" x2="600" y2="15"/><line x1="0" y1="90" x2="600" y2="90"/><line x1="0" y1="165" x2="600" y2="165"/></g>
                <polyline class="line amber" :points="trend('db_ms', maxDb)" vector-effect="non-scaling-stroke"/>
              </svg>
              <div class="axis"><span>0</span><span>{{ maxDb }} ms</span></div>
            </div>
            <div class="chart">
              <div class="chart-head"><span>API 请求速率</span><b>{{ snapshot?.requests.per_minute ?? 0 }} 次/分</b></div>
              <svg viewBox="0 0 600 180" preserveAspectRatio="none" role="img" aria-label="请求速率趋势">
                <g class="grid"><line x1="0" y1="15" x2="600" y2="15"/><line x1="0" y1="90" x2="600" y2="90"/><line x1="0" y1="165" x2="600" y2="165"/></g>
                <polyline class="line blue" :points="trend('requests', maxReq)" vector-effect="non-scaling-stroke"/>
              </svg>
              <div class="axis"><span>0</span><span>{{ maxReq }} 次/分</span></div>
            </div>
          </div>
        </section>

        <section class="panel audit-panel" aria-label="操作审计">
          <div class="panel-head"><h2>操作审计</h2><small>最近的管理员设置变更</small></div>
          <p v-if="!audit.length" class="empty-tip">暂无管理员操作记录。修改右侧系统设置后会在此留痕。</p>
          <ol v-else class="audit-list">
            <li v-for="item in audit.slice(0, 8)" :key="item.id" class="audit-item">
              <span class="audit-when">{{ when(item.created_at) }}</span>
              <span class="audit-actor">{{ item.actor }}</span>
              <div class="audit-lines"><p v-for="line in auditLines(item)" :key="line">{{ line }}</p></div>
            </li>
          </ol>
        </section>
      </main>

      <aside class="side-col">
        <section class="panel health-panel" aria-label="服务健康">
          <div class="panel-head"><h2>服务健康</h2><span class="health-badge" :class="health.cls">{{ health.label }}</span></div>
          <dl class="health-list">
            <div><dt>运行时长</dt><dd>{{ fmtUptime(snapshot?.system.uptime_seconds) }}</dd></div>
            <div><dt>主机平台</dt><dd>{{ snapshot?.system.platform || '—' }}</dd></div>
            <div><dt>CPU 核心 / 占用</dt><dd>{{ snapshot?.system.cores ?? '—' }} 核 · {{ snapshot?.system.cpu_percent ?? '—' }}%</dd></div>
            <div><dt>进程内存 RSS</dt><dd>{{ fmtBytes(snapshot?.system.process_rss) }} · {{ snapshot?.system.process_threads ?? '—' }} 线程</dd></div>
            <div><dt>系统内存</dt><dd>{{ fmtBytes(snapshot?.system.memory_used) }} / {{ fmtBytes(snapshot?.system.memory_total) }}（{{ snapshot?.system.memory_percent ?? '—' }}%）</dd></div>
            <div><dt>磁盘占用</dt><dd>{{ snapshot?.disk.percent ?? '—' }}% · 剩余 {{ fmtBytes(snapshot?.disk.free) }}</dd></div>
            <div><dt>数据库</dt><dd>{{ snapshot?.database.version || snapshot?.database.vendor || '—' }}<small v-if="!snapshot?.database.ok && snapshot?.database.error"> 连接失败：{{ snapshot?.database.error }}</small></dd></div>
            <div><dt>API 请求统计</dt><dd>累计 {{ num(snapshot?.requests.total) }} · 错误 {{ num(snapshot?.requests.errors) }} · 平均 {{ snapshot?.requests.avg_ms ?? 0 }} ms</dd></div>
            <div><dt>Django / Python</dt><dd>{{ snapshot?.app.django || '—' }} / {{ snapshot?.app.python || '—' }}</dd></div>
            <div><dt>被测版本</dt><dd class="mono">{{ snapshot?.app.commit || '—' }}</dd></div>
          </dl>
          <p class="health-note">{{ snapshot?.app.worker || '单进程 ASGI' }}。指标来自当前服务进程与同机操作系统，不包含其他物理主机。</p>
        </section>

        <section class="panel settings-panel" aria-label="系统设置">
          <div class="panel-head"><h2>系统设置</h2><small>保存后即时生效并通知在线客户端</small></div>
          <form class="settings-form" @submit.prevent="saveSettings">
            <label>站点名称<input v-model="form.site_name" aria-label="站点名称" maxlength="30" required placeholder="例如：洛讯"></label>
            <label>系统公告<textarea v-model="form.announcement" aria-label="系统公告" maxlength="300" rows="3" placeholder="留空则不显示；最多 300 字，保存后以右上角提醒显示，可关闭并保留在信箱"></textarea><small class="count">{{ form.announcement.length }} / 300</small></label>
            <label class="switch-row"><input v-model="form.registration_enabled" type="checkbox" aria-label="开放新用户注册"><span><b>开放新用户注册</b><small>关闭后登录页隐藏注册入口，服务端也会拒绝新注册请求</small></span></label>
            <label>上传上限（MiB）<input v-model.number="form.max_upload_mb" type="number" aria-label="上传上限" min="1" max="512" step="1" required><small class="count">允许 1–512，影响新文件/文件夹上传初始化；桌面端封装上限仍为 512 MiB</small></label>
            <p v-if="saveErr" class="save-err" role="alert">{{ saveErr }}</p>
            <div class="settings-actions">
              <button class="ghost" type="button" :disabled="saving || !dirty" @click="refreshSettings">撤销更改</button>
              <button class="primary" type="submit" :disabled="saving">{{ saving ? '保存中…' : '保存设置' }}</button>
            </div>
          </form>
        </section>
      </aside>
    </div>
    <footer class="console-foot">洛讯管理员控制台 · 数据每 2 秒由服务端真实采样并推送 · 仅管理员账号可访问 · 审计记录保存于数据库</footer>
  </div>
</template>

<style>
.admin-gate {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 18px;
  min-height: 100dvh;
  padding: 24px;
  background-color: var(--bg);
  background-image: var(--bg-pattern), var(--admin-bg-image);
  background-size: var(--bg-size), auto, auto, auto;
  background-repeat: repeat, no-repeat, no-repeat;
  color: var(--ink);
  font: 15px/1.6 var(--font-body);
}
.admin-gate *,
.admin-console * {
  box-sizing: border-box;
}
.gate-card {
  width: min(440px, 100%);
  padding: 36px 36px 32px;
  border: 1px solid var(--line);
  border-radius: 22px;
  background: var(--paper);
  box-shadow: var(--shadow-lg);
}
.gate-brand,
.console-brand {
  display: flex;
  align-items: center;
  gap: 12px;
}
.brand-mark {
  display: grid;
  place-items: center;
  flex: none;
  width: 46px;
  height: 46px;
  border-radius: 14px;
  background: var(--admin-mark-bg);
  color: var(--admin-mark-ink);
  font: 800 17px var(--font-mono);
  letter-spacing: .04em;
  box-shadow: var(--shadow-sm);
}
.gate-brand b {
  display: block;
  color: var(--ink-strong);
  font: 600 19px/1.4 var(--font-display);
  letter-spacing: .05em;
}
.gate-brand small {
  display: block;
  color: var(--accent);
  font: 10px var(--font-mono);
  letter-spacing: .14em;
}
.gate-card form {
  margin-top: 24px;
}
.gate-card h1 {
  margin: 0 0 8px;
  color: var(--ink-strong);
  font: 600 28px/1.3 var(--font-display);
  letter-spacing: .06em;
}
.gate-tip {
  margin: 0 0 18px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.7;
}
.gate-tip a {
  color: var(--accent);
  text-decoration: none;
  border-bottom: 1px solid currentColor;
}
.gate-card form > label {
  display: block;
  margin: 14px 0;
  color: var(--ink);
  font-size: 12.5px;
  font-weight: 600;
  letter-spacing: .04em;
}
.gate-card input {
  display: block;
  width: 100%;
  margin-top: 6px;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: 11px;
  outline: none;
  background: var(--input-bg);
  color: var(--ink);
  font-size: 14px;
}
.gate-card input:focus {
  border-color: var(--accent);
  box-shadow: 0 0 0 4px var(--accent-glow);
}
.admin-gate .enter {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  margin-top: 8px;
  padding: 12px 16px;
  border: 0;
  border-radius: 11px;
  background: var(--accent);
  color: var(--accent-contrast);
  font-size: 14px;
  font-weight: 700;
  text-align: center;
  text-decoration: none;
  cursor: pointer;
  box-shadow: 0 10px 22px var(--accent-glow);
}
.admin-gate .enter:hover {
  background: var(--accent-strong);
  border-color: transparent;
}
.admin-gate .enter:disabled {
  opacity: .6;
  cursor: default;
}
.gate-error {
  margin: 12px 0;
  padding: 9px 11px;
  border: 1px solid color-mix(in srgb, var(--danger) 28%, transparent);
  border-radius: 10px;
  background: var(--danger-soft);
  color: var(--danger);
  font-size: 13px;
  line-height: 1.6;
}
.gate-denied {
  margin-top: 24px;
}
.gate-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.gate-actions .enter {
  flex: 1;
  width: auto;
}
.admin-gate .ghost {
  padding: 11px 16px;
  border: 1px solid var(--line);
  border-radius: 11px;
  background: var(--input-bg);
  color: var(--ink);
  cursor: pointer;
}
.admin-gate .ghost:hover {
  border-color: var(--line-strong);
  background: var(--hover-bg);
}
.gate-foot {
  margin: 0;
  color: var(--faint);
  font: 11px var(--font-mono);
  letter-spacing: .08em;
}

.admin-console {
  --panel: var(--admin-panel);
  --panel2: var(--admin-panel-2);
  --line: var(--admin-line);
  --line-soft: var(--admin-line-soft);
  --text: var(--admin-text);
  --muted: var(--admin-muted);
  --faint: var(--admin-faint);
  --cyan: var(--admin-cyan);
  --blue: var(--admin-blue);
  --violet: var(--admin-violet);
  --amber: var(--admin-amber);
  --bad: var(--admin-bad);
  min-height: 100dvh;
  padding: 20px 24px 22px;
  overflow: auto;
  background-color: var(--admin-bg);
  background-image: var(--admin-bg-image);
  background-attachment: fixed;
  color: var(--text);
  font: 14px/1.55 var(--font-body);
}
.admin-console button,
.admin-console input,
.admin-console textarea,
.admin-console select {
  font: inherit;
  color: inherit;
}
.console-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 16px;
  padding-bottom: 15px;
  border-bottom: 1px solid var(--line);
}
.console-brand strong {
  display: block;
  color: var(--ink-strong);
  font: 600 23px/1.3 var(--font-display);
  letter-spacing: .06em;
}
.console-brand strong small {
  margin-left: 6px;
  color: var(--accent);
  font: 500 12px var(--font-body);
  letter-spacing: .06em;
}
.console-brand p {
  margin: 3px 0 0;
  color: var(--faint);
  font: 10px var(--font-mono);
  letter-spacing: .17em;
}
.head-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 9px;
}
.live-badge {
  padding: 5px 11px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--panel);
  color: var(--muted);
  font-size: 12px;
}
.live-badge.live {
  border-color: color-mix(in srgb, var(--cyan) 38%, transparent);
  background: var(--admin-live-bg);
  color: var(--cyan);
}
.live-badge.live::before {
  content: '';
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 6px;
  border-radius: 50%;
  background: var(--cyan);
  box-shadow: 0 0 8px var(--cyan);
}
.live-badge.offline {
  border-color: color-mix(in srgb, var(--amber) 45%, transparent);
  color: var(--amber);
}
.head-clock {
  padding: 0 6px;
  color: var(--muted);
  font: 12.5px var(--font-mono);
}
.admin-console .ghost {
  padding: 6px 11px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: var(--panel);
  color: var(--muted);
  cursor: pointer;
  font-size: 12px;
  text-decoration: none;
  white-space: nowrap;
}
.admin-console .ghost:hover:not(:disabled) {
  border-color: var(--cyan);
  background: var(--panel2);
  color: var(--ink-strong);
}
.admin-console .ghost:disabled {
  opacity: .45;
  cursor: default;
}
.console-alert {
  margin: 12px 0 0;
  padding: 9px 13px;
  border: 1px solid var(--warn-line);
  border-radius: 10px;
  background: var(--warn-soft);
  color: var(--warn);
  font-size: 13px;
}
.console-alert button {
  margin-left: 10px;
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
  text-decoration: underline;
}
.kpis {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 12px;
  margin: 16px 0;
}
.kpi {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
  padding: 15px 14px;
  border: 1px solid var(--line);
  border-radius: 15px;
  background: var(--panel);
  box-shadow: var(--admin-shadow);
}
.kpi-icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 35px;
  height: 35px;
  border-radius: 10px;
  background: var(--admin-kpi-icon-bg);
  color: var(--cyan);
  font-size: 17px;
}
.kpi small {
  display: block;
  color: var(--muted);
  font-size: 12px;
}
.kpi b {
  display: block;
  margin: 2px 0;
  color: var(--ink-strong);
  font: 600 30px/1.25 var(--font-mono);
  font-variant-numeric: tabular-nums;
}
.kpi p {
  margin: 0;
  color: var(--faint);
  font-size: 12px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.kpi-online {
  border-color: color-mix(in srgb, var(--cyan) 36%, var(--line));
  background: linear-gradient(155deg, var(--panel), var(--panel2));
}
.kpi-online b {
  color: var(--cyan);
}
.console-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.9fr) minmax(310px, 1fr);
  align-items: start;
  gap: 14px;
}
.main-col,
.side-col {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}
.panel {
  min-width: 0;
  padding: 17px;
  border: 1px solid var(--line);
  border-radius: 15px;
  background: var(--panel);
  box-shadow: var(--admin-shadow);
}
.panel-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 12px;
}
.panel-head h2 {
  margin: 0;
  color: var(--ink-strong);
  font: 600 17px/1.4 var(--font-display);
  letter-spacing: .05em;
}
.panel-head small {
  color: var(--faint);
  font-size: 12px;
}
.chart {
  min-width: 0;
  margin-top: 6px;
}
.chart-wide {
  margin-top: 0;
}
.chart-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 4px;
  color: var(--muted);
  font-size: 12px;
}
.chart-head b {
  color: var(--cyan);
  font: 600 15px var(--font-mono);
}
.legend {
  display: flex;
  gap: 12px;
}
.legend em {
  font: 12px var(--font-mono);
  font-style: normal;
}
.legend .cyan {
  color: var(--cyan);
}
.legend .violet {
  color: var(--violet);
}
.legend em::before {
  content: '';
  display: inline-block;
  width: 8px;
  height: 8px;
  margin-right: 4px;
  border-radius: 50%;
  background: currentColor;
}
.chart svg {
  display: block;
  width: 100%;
  height: 168px;
  border: 1px solid var(--line-soft);
  border-radius: 10px;
  background: var(--admin-chart-bg);
}
.chart-wide svg {
  height: 180px;
}
.chart .grid line {
  stroke: var(--admin-grid);
  stroke-width: 1;
  stroke-dasharray: 3 4;
}
.chart .line {
  fill: none;
  stroke-width: 2.2;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.line.cpu {
  stroke: var(--cyan);
}
.line.mem {
  stroke: var(--violet);
}
.line.amber {
  stroke: var(--amber);
}
.line.blue {
  stroke: var(--blue);
}
.axis {
  display: flex;
  justify-content: space-between;
  padding: 3px 2px 0;
  color: var(--faint);
  font: 11px var(--font-mono);
}
.chart-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-top: 12px;
}
.audit-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.audit-item {
  display: grid;
  grid-template-columns: auto auto minmax(0, 1fr);
  align-items: start;
  gap: 10px;
  padding: 9px 11px;
  border: 1px solid var(--line-soft);
  border-radius: 10px;
  background: var(--panel2);
}
.audit-when {
  color: var(--faint);
  font: 12px var(--font-mono);
  white-space: nowrap;
}
.audit-actor {
  color: var(--cyan);
  font-size: 12px;
  white-space: nowrap;
}
.audit-lines p {
  margin: 0;
  color: var(--text);
  font-size: 12px;
  line-height: 1.65;
  overflow-wrap: anywhere;
}
.empty-tip {
  margin: 0;
  color: var(--faint);
  font-size: 13px;
}
.health-badge {
  padding: 2px 10px;
  border: 1px solid var(--line);
  border-radius: 999px;
  font-size: 12px;
}
.health-badge.ok {
  border-color: color-mix(in srgb, var(--admin-ok) 38%, transparent);
  background: var(--admin-live-bg);
  color: var(--admin-ok);
}
.health-badge.bad {
  border-color: color-mix(in srgb, var(--bad) 40%, transparent);
  background: var(--danger-soft);
  color: var(--bad);
}
.health-badge.warn {
  border-color: var(--warn-line);
  background: var(--warn-soft);
  color: var(--amber);
}
.health-badge.wait {
  color: var(--muted);
}
.health-list {
  display: flex;
  flex-direction: column;
  margin: 0;
}
.health-list > div {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 0;
  border-bottom: 1px dashed var(--line-soft);
  font-size: 12.5px;
}
.health-list > div:last-child {
  border-bottom: 0;
}
.health-list dt {
  color: var(--muted);
  white-space: nowrap;
}
.health-list dd {
  margin: 0;
  color: var(--text);
  text-align: right;
  overflow-wrap: anywhere;
}
.health-list dd small {
  display: block;
  color: var(--bad);
}
.health-list dd.mono {
  color: var(--cyan);
  font-family: var(--font-mono);
}
.health-note {
  margin: 8px 0 0;
  color: var(--faint);
  font-size: 11.5px;
  line-height: 1.65;
}
.settings-form label {
  display: block;
  margin: 11px 0;
  color: var(--muted);
  font-size: 12.5px;
}
.settings-form input:not([type=checkbox]),
.settings-form textarea {
  display: block;
  width: 100%;
  margin-top: 5px;
  padding: 10px 11px;
  border: 1px solid var(--line);
  border-radius: 9px;
  outline: none;
  background: var(--admin-input-bg);
  color: var(--text);
  font-size: 13px;
  resize: vertical;
}
.settings-form input:not([type=checkbox]):focus,
.settings-form textarea:focus {
  border-color: var(--cyan);
  box-shadow: 0 0 0 3px var(--accent-glow);
}
.settings-form .count {
  display: block;
  margin-top: 4px;
  color: var(--faint);
  font-size: 11px;
  line-height: 1.55;
}
.switch-row {
  display: flex !important;
  align-items: flex-start;
  gap: 9px;
  padding: 11px;
  border: 1px solid var(--line-soft);
  border-radius: 10px;
  background: var(--panel2);
  cursor: pointer;
}
.switch-row input {
  width: 16px;
  height: 16px;
  margin-top: 2px;
  accent-color: var(--cyan);
}
.switch-row b {
  display: block;
  color: var(--ink-strong);
  font-size: 13px;
  font-weight: 500;
}
.switch-row small {
  display: block;
  margin-top: 2px;
  color: var(--muted);
  font-size: 11.5px;
  line-height: 1.55;
}
.save-err {
  margin: 8px 0;
  color: var(--bad);
  font-size: 12.5px;
}
.settings-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 12px;
}
.admin-console .primary {
  padding: 9px 17px;
  border: 0;
  border-radius: 9px;
  background: var(--accent);
  color: var(--accent-contrast);
  cursor: pointer;
  font-size: 13px;
  font-weight: 700;
  box-shadow: 0 8px 18px var(--accent-glow);
}
.admin-console .primary:hover:not(:disabled) {
  background: var(--accent-strong);
}
.admin-console .primary:disabled {
  opacity: .55;
  cursor: default;
}
.console-foot {
  margin-top: 16px;
  color: var(--faint);
  font-size: 11.5px;
  text-align: center;
  letter-spacing: .02em;
}
@media (max-width: 1180px) {
  .kpis {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .console-grid {
    grid-template-columns: 1fr;
  }
  .side-col {
    display: grid;
    grid-template-columns: 1fr 1fr;
    align-items: start;
  }
}
@media (max-width: 760px) {
  .admin-console {
    padding: 12px;
  }
  .kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 9px;
  }
  .kpi {
    padding: 12px;
  }
  .kpi b {
    font-size: 25px;
  }
  .kpi-icon {
    display: none;
  }
  .chart-row {
    grid-template-columns: 1fr;
  }
  .side-col {
    display: flex;
  }
  .console-head {
    gap: 10px;
  }
  .head-meta {
    width: 100%;
    justify-content: flex-start;
  }
  .audit-item {
    grid-template-columns: 1fr;
    gap: 3px;
  }
  .gate-card {
    padding: 28px 22px;
  }
}
</style>
