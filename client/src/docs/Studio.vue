<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onMounted, onUnmounted, ref, shallowRef } from 'vue'
import * as Y from 'yjs'
import { api, connectionLost, me, onEvent } from '../api'
import { exportDoc, mapSVG, markdownText, renderMarkdown, richDocument, richHTML } from './export'
import { useNotifications } from '../notifications'
import ThemeLoader from '../theme/ThemeLoader.vue'

const editors = {
  rich: defineAsyncComponent(() => import('./Rich.vue')),
  markdown: defineAsyncComponent(() => import('./Markdown.vue')),
  map: defineAsyncComponent(() => import('./MindMap.vue')),
}
const props = defineProps<{space:string; item:{id:string; title:string; kind:keyof typeof editors; created_by?:number}}>()
const emit = defineEmits<{close:[]}>()
const url = `spaces/${props.space}/documents/${props.item.id}`
const connection_id = crypto.randomUUID()
const { pushNotice: notify } = useNotifications()
const names = ref<string[]>([]), revision = ref(0), epoch = ref(0), ready = ref(false), dirty = ref(false)
const saving = ref(false), saveError = ref(''), syncError = ref('')
const doc = shallowRef(new Y.Doc()), docKey = ref(0)
let alive = true, pulling = false, again = false, timer = 0, heartbeat = 0, loadToken = 0
let pending:Uint8Array[] = []
let batch:{op_id:string;data:string;epoch:number}|undefined
const isCreator = computed(() => props.item.created_by === me.value?.id)
function encode(data:Uint8Array) {
  let text=''
  for(let i=0;i<data.length;i+=16384) text+=String.fromCharCode(...data.subarray(i,i+16384))
  return btoa(text)
}
const decode = (data:string) => Uint8Array.from(atob(data), c=>c.charCodeAt(0))
function attach(target:Y.Doc) {
  target.on('update',(update:Uint8Array,origin:unknown)=>{
    if (origin==='remote' || !alive) return
    dirty.value=true
    pending.push(update)
    schedule()
  })
}
attach(doc.value)
// A restore starts a new server epoch; rebuild the local doc from its full-state snapshot.
async function loadEpoch(target:number) {
  const token=++loadToken
  ready.value=false
  const old=doc.value
  const fresh=new Y.Doc()
  doc.value=fresh
  docKey.value++
  attach(fresh)
  old.destroy()
  epoch.value=target
  revision.value=0
  pending=[]
  batch=undefined
  dirty.value=false
  let after=0
  try {
    while (alive && token===loadToken) {
      const page=await api<{revision:number;epoch:number;items:{revision:number;data:string}[]}>(`${url}?after=${after}`)
      if (!alive || token!==loadToken) return
      if (page.epoch!==epoch.value) { epoch.value=page.epoch; after=0; continue }
      for (const item of page.items) {
        Y.applyUpdate(doc.value,decode(item.data),'remote')
        revision.value=item.revision
      }
      if (!page.items.length || revision.value>=page.revision) break
      after=revision.value
    }
    if (alive && token===loadToken) { ready.value=true; syncError.value='' }
  } catch(e:any) { if (token===loadToken) syncError.value=`无法载入文档：${e.message}` }
}
async function pull() {
  if (pulling) { again=true; return }
  pulling=true
  const token=loadToken
  try {
    do {
      again=false
      const page=await api<{revision:number;epoch:number;items:{revision:number;data:string}[]}>(`${url}?after=${revision.value}`)
      if (!alive || token!==loadToken) return
      if (page.epoch!==epoch.value) { await loadEpoch(page.epoch); return }
      for (const item of page.items) {
        if (item.revision!==revision.value+1) throw Error('更新序号不连续')
        Y.applyUpdate(doc.value,decode(item.data),'remote')
        revision.value=item.revision
      }
      if (revision.value<page.revision) again=true
    } while (again)
    ready.value=true
    syncError.value=''
  } catch(e:any) { syncError.value=`无法同步文档：${e.message}` }
  finally { pulling=false }
}
function schedule() {
  if (!timer) timer=window.setTimeout(()=>{timer=0;void save()},350)
}
async function save() {
  if (saving.value || !alive) return
  saving.value=true
  try {
    while (alive && (batch || pending.length)) {
      if (!batch) {
        batch={op_id:crypto.randomUUID(), data:encode(Y.mergeUpdates(pending)), epoch:epoch.value}
        pending=[]
      }
      await api(url,'POST',batch)
      batch=undefined
      saveError.value=''
    }
    dirty.value=false
    if (alive) void pull()
  } catch(e:any) {
    saveError.value=`未保存：${e.message}`
    // A concurrent restore invalidated this epoch; drop the stale batch and resync.
    if (e.status===409) { batch=undefined; pending=[]; dirty.value=false; void pull() }
  }
  finally { saving.value=false }
}
async function beat() {
  try {
    const result=await api<{names:string[]}>(url+'/readers','POST',{connection_id})
    names.value=result.names
  } catch { names.value=[] }
}
function sync() {
  void pull(); void beat()
  if (dirty.value) void save()
}
onEvent((type,data)=>{
  if (type==='sync') sync()
  if (type==='document.changed' && data.id===props.item.id && (data.revision>revision.value || (data.epoch && data.epoch!==epoch.value))) void pull()
  if (type==='document.readers' && data.id===props.item.id) names.value=data.names
})
async function close() {
  if (saving.value) return
  if (dirty.value) await save()
  if (!dirty.value || confirm('仍有未保存的更改，离开将丢失这些内容。确定离开？')) emit('close')
}
function warn(e:BeforeUnloadEvent) { if (dirty.value) e.preventDefault() }
function shortcut(e:KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase()==='s') { e.preventDefault(); void save() }
}
const exportError = ref(''), exporting = ref(false)
async function exportNow() {
  exporting.value=true; exportError.value=''
  try {
    await exportDoc(props.item.kind, props.item.title, doc.value)
    const kind = props.item.kind==='rich'?'Word 文档':props.item.kind==='markdown'?'Markdown 文档':'SVG 图片'
    notify({ kind:'success', title:'文档已导出', text:`${props.item.title} · ${kind}` })
  }
  catch(e:any) { exportError.value=`导出失败：${e.message}` }
  finally { exporting.value=false }
}
async function removeDoc() {
  if (!confirm(`删除「${props.item.title}」？所有成员将无法访问，历史版本一并删除，无法撤销。`)) return
  try {
    await api(url,'DELETE')
    notify({ kind:'success', title:'文档已删除', text:props.item.title })
    emit('close')
  } catch(e:any) { saveError.value=e.message }
}
// ---- History versions ----
type Version = {revision:number; epoch:number; actor_id:number; actor:string; created_at:string; bytes:number}
const historyDialog = ref<HTMLDialogElement>(), previewDialog = ref<HTMLDialogElement>()
const versions = ref<Version[]>([]), vBusy = ref(false), vMore = ref(false), vCursor = ref(0), historyError = ref('')
const preview = ref<{v:Version; html?:string; md?:string; svg?:string}|null>(null)
const newest = computed(()=>[...versions.value].reverse())
const epochStarts = computed(()=>{
  const starts = new Map<number,number>()
  for (const v of versions.value) if (!starts.has(v.epoch) || v.revision<starts.get(v.epoch)!) starts.set(v.epoch,v.revision)
  return starts
})
const vTime = new Intl.DateTimeFormat('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})
async function openHistory() {
  versions.value=[]; vCursor.value=0; vMore.value=false; historyError.value=''
  historyDialog.value?.showModal()
  await loadVersions()
}
async function loadVersions() {
  if (vBusy.value) return
  vBusy.value=true
  try {
    const page=await api<{items:Version[];has_more:boolean;next_cursor:number}>(`${url}/versions?after=${vCursor.value}&limit=50`)
    versions.value.push(...page.items)
    vCursor.value=page.next_cursor
    vMore.value=page.has_more
  } catch(e:any) { historyError.value=e.message }
  finally { vBusy.value=false }
}
// Rebuild a historical snapshot by replaying that epoch's updates up to the chosen revision.
async function snapshotAt(v:Version):Promise<Y.Doc> {
  const d = new Y.Doc()
  let after = 0
  for (let guard=0; guard<200; guard++) {
    const page = await api<{items:{revision:number;data:string}[]}>(`${url}?after=${after}&epoch=${v.epoch}`)
    const items = page.items.filter(i=>i.revision<=v.revision)
    for (const item of items) Y.applyUpdate(d, decode(item.data))
    const last = page.items[page.items.length-1]
    if (!last || last.revision>=v.revision) break
    after = last.revision
  }
  return d
}
async function viewVersion(v:Version) {
  if (vBusy.value) return
  vBusy.value=true; historyError.value=''
  try {
    const d = await snapshotAt(v)
    if (props.item.kind==='rich') preview.value={v, html:richDocument(`${props.item.title} · R${v.revision}`, richHTML(d))}
    else if (props.item.kind==='markdown') preview.value={v, md:renderMarkdown(markdownText(d))}
    else preview.value={v, svg:mapSVG(d)}
    d.destroy()
    await nextTick()
    previewDialog.value?.showModal()
  } catch(e:any) { historyError.value=`无法读取该版本：${e.message}` }
  finally { vBusy.value=false }
}
async function restoreVersion(v:Version) {
  if (vBusy.value) return
  if (!confirm(`恢复到 R${v.revision}（${v.actor}）？\n所有成员将同步到该版本，未保存的本地修改会被丢弃。`)) return
  vBusy.value=true; historyError.value=''
  try {
    const d = await snapshotAt(v)
    const data = encode(Y.encodeStateAsUpdate(d))
    d.destroy()
    if (data.length>4200000) throw Error('文档内容过大，无法整份恢复，请拆分文档')
    const res = await api<{revision:number;epoch:number}>(`${url}/restore`,'POST',{revision:v.revision, data, op_id:crypto.randomUUID()})
    previewDialog.value?.close()
    historyDialog.value?.close()
    await loadEpoch(res.epoch)
    notify({ kind:'success', title:'文档已恢复', text:`已恢复到 R${v.revision}` })
  } catch(e:any) { historyError.value=`恢复失败：${e.message}` }
  finally { vBusy.value=false }
}
onMounted(()=>{
  sync(); heartbeat=window.setInterval(beat,12000)
  window.addEventListener('beforeunload',warn)
})
onUnmounted(()=>{
  alive=false;clearTimeout(timer);clearInterval(heartbeat)
  window.removeEventListener('beforeunload',warn)
  void api(url+'/readers','DELETE',{connection_id}).catch(()=>{})
  doc.value.destroy()
})
</script>

<template>
  <section class="studio" @keydown.capture="shortcut">
    <header>
      <button @click="close" :disabled="saving">← 空间</button>
      <h2 :title="item.title">{{ item.title }}</h2>
      <small class="readers" :title="names.join('、')">参与者 {{ names.length }} · {{ names.join('、') }}</small>
      <small role="status">{{ !ready?'载入中':saving?'保存中':dirty?'未保存':connectionLost?'离线':`已保存 · R${revision}` }}</small>
      <button class="save" :disabled="!ready || saving" @click="save">保存</button>
      <button :disabled="!ready || exporting" @click="exportNow" title="导出当前内容">导出 {{ item.kind==='rich'?'Word (.docx)':item.kind==='markdown'?'.md':'.svg' }}</button>
      <button :disabled="!ready" @click="openHistory">历史版本</button>
      <button v-if="isCreator" class="del" title="仅创建者可删除" @click="removeDoc">删除</button>
    </header>
    <div v-if="syncError || saveError || connectionLost" role="alert">{{ saveError || syncError || '实时连接已中断，更改暂留当前页面，重连后同步' }} <button @click="sync">重试</button></div>
    <div v-if="exportError" role="alert">{{ exportError }}</div>
    <component v-if="ready" :is="editors[item.kind]" :key="docKey" :doc="doc" />
    <div v-else class="studio-loader"><ThemeLoader compact label="正在载入文档…" /></div>
    <dialog ref="historyDialog" class="versions" aria-labelledby="versions-title">
      <header><h3 id="versions-title">历史版本 · {{ item.title }}</h3><button aria-label="关闭" @click="historyDialog?.close()">关闭 ×</button></header>
      <p class="hint">恢复会以所选快照生成一个新版本并同步给全部成员；未保存的本地修改将被丢弃。</p>
      <p v-if="historyError" role="alert">{{ historyError }}</p>
      <div class="vlist">
        <p v-if="vBusy && !versions.length">正在读取版本记录…</p>
        <div v-for="v in newest" :key="v.revision" class="vrow">
          <strong>R{{ v.revision }}</strong>
          <span>{{ v.actor }} · {{ vTime.format(new Date(v.created_at)) }}</span>
          <em v-if="v.epoch>1 && epochStarts.get(v.epoch)===v.revision">恢复点</em>
          <button :disabled="vBusy" @click="viewVersion(v)">查看</button>
          <button :disabled="vBusy" @click="restoreVersion(v)">恢复</button>
        </div>
        <p v-if="!versions.length && !vBusy">还没有已保存的版本。</p>
      </div>
      <footer><span>已载入 {{ versions.length }} 个版本</span><button v-if="vMore" :disabled="vBusy" @click="loadVersions">加载更多</button></footer>
    </dialog>
    <dialog ref="previewDialog" class="preview" aria-labelledby="preview-title" @close="preview=null">
      <header><h3 id="preview-title">R{{ preview?.v.revision }} 快照（只读）</h3><button aria-label="关闭" @click="previewDialog?.close()">关闭 ×</button></header>
      <iframe v-if="preview?.html" :srcdoc="preview.html" sandbox="" title="富文本版本快照"></iframe>
      <article v-else-if="preview?.md" class="md-view" v-html="preview.md"></article>
      <div v-else-if="preview?.svg" class="svg-view" v-html="preview.svg"></div>
      <footer><button class="restore" :disabled="vBusy" @click="preview && restoreVersion(preview.v)">恢复此版本</button></footer>
    </dialog>
  </section>
</template>

<style scoped>
.studio { height: 100%; min-width: 0; display: flex; flex-direction: column; overflow: hidden; background: var(--bg); color: var(--ink); }
.studio > header { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 12px 18px; border-bottom: 1px solid var(--line); background: var(--panel); }
h2, .readers { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
h2 { flex: 1; min-width: 5em; margin: 0; color: var(--ink-strong); font: 600 19px/1.4 var(--font-display); letter-spacing: .04em; }
.readers { max-width: 34%; }
small { color: var(--muted); font-size: 12px; }
.studio > header button { flex: none; padding: 7px 11px; border: 1px solid var(--line); border-radius: 8px; background: var(--input-bg); color: var(--ink); font-size: 12.5px; white-space: nowrap; }
.studio > header button:hover:not(:disabled) { border-color: var(--line-strong); background: var(--hover-bg); }
.studio > header .save { border-color: transparent; background: var(--accent); color: var(--accent-contrast); font-weight: 600; }
.studio > header .save:hover:not(:disabled) { border-color: transparent; background: var(--accent-strong); }
.studio > header .del, .del { color: var(--danger); }
.studio-loader { flex: 1; display: grid; place-items: center; }
div[role=alert] { padding: 8px 16px; border-bottom: 1px solid var(--warn-line); background: var(--warn-soft); color: var(--warn); overflow-wrap: anywhere; }
div[role=alert] button { margin-left: 8px; padding: 4px 9px; border: 1px solid var(--warn-line); border-radius: 7px; background: transparent; color: inherit; font-size: 12px; text-decoration: underline; }
dialog.versions, dialog.preview { width: min(760px, 94vw); max-height: 86dvh; padding: 20px 22px; border: 1px solid var(--line); border-radius: 18px; background: var(--paper); color: var(--ink); box-shadow: var(--shadow-lg); }
dialog::backdrop { background: rgba(3, 16, 30, .56); backdrop-filter: blur(4px); }
dialog header { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; padding: 0; border: none; background: none; }
dialog h3 { flex: 1; min-width: 0; margin: 0; overflow: hidden; color: var(--ink-strong); font: 600 17px/1.4 var(--font-display); letter-spacing: .04em; text-overflow: ellipsis; white-space: nowrap; }
dialog button { padding: 7px 11px; border: 1px solid var(--line); border-radius: 8px; background: var(--input-bg); color: var(--ink); font-size: 12.5px; }
dialog button:hover:not(:disabled) { border-color: var(--line-strong); background: var(--hover-bg); }
dialog .restore { border-color: transparent; background: var(--accent); color: var(--accent-contrast); font-weight: 600; }
dialog .restore:hover:not(:disabled) { border-color: transparent; background: var(--accent-strong); }
.hint { margin: 0 0 8px; color: var(--muted); font-size: 12px; line-height: 1.65; }
dialog [role=alert] { padding: 7px 10px; border: 1px solid var(--warn-line); border-radius: 8px; background: var(--warn-soft); color: var(--warn); font-size: 13px; }
.vlist { display: flex; flex-direction: column; max-height: 48dvh; overflow: auto; }
.vrow { display: flex; align-items: center; gap: 10px; padding: 10px 4px; border-bottom: 1px solid var(--line-soft); font-size: 13px; }
.vrow strong { min-width: 3.5em; font-family: var(--font-mono); color: var(--ink-strong); }
.vrow span { flex: 1; min-width: 0; color: var(--muted); overflow-wrap: anywhere; }
.vrow em { flex: none; padding: 2px 7px; border: 1px solid var(--warn-line); border-radius: 999px; background: var(--warn-soft); color: var(--warn); font-size: 11.5px; font-style: normal; }
dialog footer { display: flex; align-items: center; justify-content: flex-end; gap: 10px; margin-top: 12px; }
dialog footer span { margin-right: auto; color: var(--muted); font-size: 12px; }
.preview iframe { width: 100%; height: 56dvh; border: 1px solid var(--line); border-radius: 10px; background: #ffffff; }
.md-view { max-height: 56dvh; overflow: auto; padding: 22px 24px; border: 1px solid var(--line); border-radius: 12px; background: var(--md-preview-bg); color: var(--md-preview-ink); font-size: 14px; line-height: 1.85; overflow-wrap: anywhere; }
.md-view :deep(h1), .md-view :deep(h2) { margin: 1em 0 .5em; line-height: 1.4; }
.md-view :deep(blockquote) { margin: 1em 0; padding: 1px 16px; border-left: 3px solid var(--accent); background: rgba(18, 103, 166, .06); }
.md-view :deep(code) { padding: 2px 4px; border-radius: 4px; background: rgba(18, 50, 80, .08); font: .92em/1.65 var(--font-mono); }
.md-view :deep(pre) { padding: 14px; overflow: auto; border-radius: 8px; background: var(--code-bg); color: var(--code-ink); }
.md-view :deep(pre code) { background: none; }
.md-view :deep(table) { border-collapse: collapse; }
.md-view :deep(:is(th, td)) { padding: 6px 12px; border: 1px solid var(--line-strong); }
.svg-view { max-height: 56dvh; overflow: auto; padding: 14px; border: 1px solid var(--line); border-radius: 12px; background: var(--md-preview-bg); }
.svg-view :deep(svg) { max-width: 100%; height: auto; }
@media (max-width: 700px) {
  header { gap: 6px; flex-wrap: wrap; padding: 9px; }
  h2 { font-size: 15px; }
  .readers { order: 5; width: 100%; max-width: 100%; }
  .vrow { flex-wrap: wrap; }
  .vrow span { flex-basis: 100%; order: 5; }
}
</style>
