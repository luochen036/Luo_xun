<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, onEvent } from './api'
import { desktop, useTransfer, webLimit, type Download } from './files/transfer'
import { useNotifications } from './notifications'

const props = defineProps<{space:string}>()
const url = `spaces/${props.space}/resources`
const { pushNotice: notify } = useNotifications()
type Entry = Omit<Download, 'file_id'> & {file_id:string|null; parent:string|null; creator:string; updated:string}
const rows = ref<Entry[]>([]), current = ref<string|null>(null), query = ref('')
const loading = ref(true), warning = ref(''), picker = ref<HTMLInputElement>()
const index = computed(() => new Map(rows.value.map(r => [r.id,r])))
function ancestors(id:string|null) {
  const path:Entry[] = []
  while (id) {
    const item = index.value.get(id)
    if (!item) break
    path.unshift(item)
    id = item.parent
  }
  return path
}
const crumbs = computed(() => ancestors(current.value))
const pathOf = (id:string|null) => ['根目录', ...ancestors(id).map(r => r.name)].join(' / ')
const visible = computed(() => rows.value.filter(r => r.parent === current.value && r.name.toLowerCase().includes(query.value.trim().toLowerCase()))
  .sort((a,b) => Number(!!a.file_id)-Number(!!b.file_id) || a.name.localeCompare(b.name,'zh-CN',{numeric:true})))
const date = new Intl.DateTimeFormat('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'})
const size = (n:number) => n < 1024 ? `${n} B` : n < 1048576 ? `${(n/1024).toFixed(1)} KiB` : `${(n/1048576).toFixed(2)} MiB`
function go(id:string|null) { current.value=id; query.value='' }
let generation = 0
async function refresh() {
  const version = ++generation
  try {
    const list = await api<Entry[]>(url)
    if (version !== generation) return
    rows.value = list
    warning.value = ''
    if (current.value && !index.value.has(current.value)) { go(null); notify({ kind:'info', title:'原目录已移除', text:'已返回根目录' }) }
  } catch(e:any) {
    if (version !== generation) return
    if (e.status === 404) rows.value=[]
    warning.value='资源同步失败，请检查网络或空间权限'
  } finally { if (version === generation) loading.value=false }
}
const { task,busy,phase,error,retry,send,receive,resume,discard } = useTransfer(refresh,props.space)
defineExpose({ canLeave: () => !(busy.value || task.value) || confirm(desktop
  ? '切换空间将暂停当前传输，返回该空间后可继续。确定切换？'
  : '切换空间将丢失当前网页传输进度，确定切换？') })
onMounted(refresh)
onEvent((type,data) => {
  if (type === 'sync' || (type === 'resources.changed' && data.space_id === props.space)) void refresh()
  if (type === 'sync' && retry.value && !busy.value) void resume()
})
function selected() {
  const file=picker.value?.files?.[0]
  if (file) void send(current.value,file)
  if (picker.value) picker.value.value=''
}
function download(row:Entry) {
  if (row.file_id) void receive({...row,file_id:row.file_id})
}
const dialog=ref<HTMLDialogElement>(), action=ref(''), target=ref<Entry>(), name=ref(''), destination=ref<string|null>(null)
const saving=ref(false), issue=ref('')
const destinations=computed(() => rows.value.filter(r => !r.file_id && !ancestors(r.id).some(p => p.id === target.value?.id)))
function open(kind:string,row?:Entry) {
  target.value=row; action.value=kind; name.value=row?.name ?? ''; destination.value=current.value
  issue.value=''; dialog.value?.showModal()
}
async function confirmAction() {
  if (saving.value) return
  saving.value=true; issue.value=''
  const row=target.value
  try {
    if (!row) await api(url,'POST',{kind:'directory',name:name.value,parent:destination.value})
    else {
      const payload=action.value==='移动' ? {parent:destination.value} : {name:name.value}
      await api(`${url}/${row.id}`,action.value==='删除'?'DELETE':'POST',{...payload,updated:row.updated})
    }
    dialog.value?.close(); query.value=''
    notify({ kind:'success', title: row ? `${action.value}成功` : '目录已创建', text: row ? (name.value || row.name) : name.value })
    await refresh()
  } catch(e:any) { issue.value=e.message; void refresh() }
  finally { saving.value=false }
}
</script>

<template>
  <section class="library" aria-label="共享资源库">
    <div class="bar">
      <button class="primary" :disabled="busy || !!task" @click="query=''; desktop ? send(current) : picker?.click()">上传文件</button>
      <button v-if="desktop" :disabled="busy || !!task" @click="query=''; send(current,undefined,true)">上传文件夹</button>
      <input ref="picker" type="file" hidden @change="selected">
      <button @click="open('新建目录')">新建目录</button>
      <input v-model="query" type="search" aria-label="搜索当前目录" placeholder="搜索当前目录">
    </div>
    <p>全体空间成员可管理 · {{ desktop ? '单项 ≤ 512 MiB，文件夹整包保存' : '网页 ≤ 20 MiB，大文件和文件夹请用桌面端' }}</p>
    <div v-if="task || phase || error" class="progress" role="status">
      <b v-if="task">{{ task.name }} · {{ size(task.offset) }} / {{ size(task.size) }}</b> {{ phase }}
      <progress v-if="task" :value="task.offset" :max="task.size || 1" />
      <span v-if="error" role="alert">{{ error }}</span>
      <template v-if="task && !busy"><button @click="resume">继续</button><button @click="discard">移除本地任务</button></template>
    </div>
    <div class="path">
      <button @click="go(null)">根目录</button>
      <template v-for="part in crumbs" :key="part.id"> / <button @click="go(part.id)">{{ part.name }}</button></template>
      <small>{{ visible.length }} 项</small>
    </div>
    <p v-if="warning" role="alert">{{ warning }} <button @click="refresh">重试</button></p>
    <p v-if="!visible.length && !warning" class="empty">{{ loading ? '正在同步…' : query ? '本目录没有匹配项' : '目录还是空的。上传第一份资料，或新建目录分类。' }}</p>
    <article v-for="row in visible" :key="row.id">
      <span class="kind" :class="{dir:!row.file_id}">{{ !row.file_id?'目录':row.folder?'整包':'文件' }}</span>
      <div class="info">
        <button v-if="!row.file_id" class="link" @click="go(row.id)">{{ row.name }} ›</button>
        <strong v-else>{{ row.name }}</strong>
        <small>{{ row.creator }} · {{ date.format(new Date(row.updated)) }} 更新 {{ row.file_id ? ' · '+size(row.size) : '' }}</small>
      </div>
      <div class="actions">
        <template v-if="row.file_id">
          <small v-if="!desktop && (row.folder || row.size>webLimit)">请用桌面端接收</small>
          <button v-else :disabled="busy || !!task" @click="download(row)">{{ row.folder?'保存文件夹':'下载' }}</button>
        </template>
        <button @click="open('重命名',row)">重命名</button><button @click="open('移动',row)">移动</button><button class="danger" @click="open('删除',row)">删除</button>
      </div>
    </article>
    <dialog ref="dialog" aria-labelledby="resource-title" @cancel="saving && $event.preventDefault()">
      <form @submit.prevent="confirmAction">
        <h3 id="resource-title">{{ action }}</h3>
        <p v-if="target">{{ target.name }}</p>
        <p v-if="action==='删除'">将从所有成员的资源库移除，无法撤销。非空目录需先清空。</p>
        <label v-else-if="action==='移动'">目标位置<select v-model="destination"><option :value="null">根目录</option><option v-for="d in destinations" :key="d.id" :value="d.id">{{ pathOf(d.id) }}</option></select></label>
        <label v-else>名称<input v-model.trim="name" autofocus required maxlength="255"></label>
        <p v-if="issue" role="alert">{{ issue }}</p>
        <footer><button type="button" :disabled="saving" @click="dialog?.close()">取消</button><button :class="action==='删除'?'danger':'primary'" :disabled="saving || (action==='移动' && destination===target?.parent)">确认{{ action }}</button></footer>
      </form>
    </dialog>
  </section>
</template>

<style scoped>
.library{font-size:14px;overflow-wrap:anywhere}.bar,.actions,.path,article,footer{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
button,input,select{font:inherit;padding:8px 11px}.primary{background:var(--accent);color:white}.danger,[role=alert]{color:#a23a22}.bar input[type=search]{margin-left:auto;flex:1 1 156px;max-width:260px}
p,small{color:var(--muted);font-size:13px}small{display:block}.path{padding:10px;background:#edf3ec;border-radius:8px;color:var(--muted)}.path small{margin-left:auto}
.path button,.actions button,.link{border:none;background:none;color:var(--accent);padding:4px;text-align:left}.actions .danger{color:#a23a22}.actions button:hover,.link:hover,.path button:hover{text-decoration:underline}
article{padding:14px 0;border-bottom:1px solid var(--line);gap:12px}.kind{padding:6px 8px;border-radius:5px;background:#e3eee9;color:#215946;font-size:12px}.dir{background:#faebce;color:#785312}.info{flex:1 1 150px;min-width:0}.link{padding:0;font-weight:bold;overflow-wrap:anywhere}.empty{text-align:center;padding:32px 8px;border:1px dashed var(--line);border-radius:8px}
.progress{background:#edf3ec;border-radius:8px;padding:12px;margin:10px 0}progress{display:block;width:100%;accent-color:var(--accent)}dialog{width:min(400px,90vw);border:1px solid var(--line);border-radius:14px;color:inherit;padding:22px}dialog::backdrop{background:#123d3455}h3{margin:0 0 14px}dialog input,select{display:block;width:100%;margin-top:6px}footer{justify-content:flex-end;margin-top:20px}
@media(max-width:720px){.bar input[type=search]{max-width:none}.actions{flex-basis:100%}.actions button{min-height:38px}}
</style>
