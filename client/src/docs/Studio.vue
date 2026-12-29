<script setup lang="ts">
import { defineAsyncComponent, onMounted, onUnmounted, ref } from 'vue'
import * as Y from 'yjs'
import { api, onEvent, online } from '../api'

const editors = {
  rich: defineAsyncComponent(() => import('./Rich.vue')),
  markdown: defineAsyncComponent(() => import('./Markdown.vue')),
  map: defineAsyncComponent(() => import('./MindMap.vue')),
}
const props = defineProps<{space:string; item:{id:string; title:string; kind:keyof typeof editors}}>()
const emit = defineEmits<{close:[]}>()
const doc = new Y.Doc()
const url = `spaces/${props.space}/documents/${props.item.id}`
const connection_id = crypto.randomUUID()
const names = ref<string[]>([]), revision = ref(0), ready = ref(false), dirty = ref(false)
const saving = ref(false), saveError = ref(''), syncError = ref('')
let alive = true, pulling = false, again = false, timer = 0, heartbeat = 0
let pending:Uint8Array[] = []
let batch:{op_id:string;data:string}|undefined
function encode(data:Uint8Array) {
  let text=''
  for(let i=0;i<data.length;i+=16384) text+=String.fromCharCode(...data.subarray(i,i+16384))
  return btoa(text)
}
async function pull() {
  if (pulling) { again=true; return }
  pulling=true
  try {
    do {
      again=false
      const page=await api<{revision:number;items:{revision:number;data:string}[]}>(`${url}?after=${revision.value}`)
      if (!alive) return
      for (const item of page.items) {
        if (item.revision!==revision.value+1) throw Error('更新序号不连续')
        Y.applyUpdate(doc,Uint8Array.from(atob(item.data),c=>c.charCodeAt(0)),'remote')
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
doc.on('update',(update:Uint8Array,origin:unknown)=>{
  if (origin==='remote' || !alive) return
  dirty.value=true
  pending.push(update)
  schedule()
})
async function save() {
  if (saving.value || !alive) return
  saving.value=true
  try {
    while (alive && (batch || pending.length)) {
      if (!batch) {
        batch={op_id:crypto.randomUUID(), data:encode(Y.mergeUpdates(pending))}
        pending=[]
      }
      await api(url,'POST',batch)
      batch=undefined
      saveError.value=''
    }
    dirty.value=false
    if (alive) void pull()
  } catch(e:any) { saveError.value=`未保存：${e.message}` }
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
  if (type==='document.changed' && data.id===props.item.id && data.revision>revision.value) void pull()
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
onMounted(()=>{
  sync(); heartbeat=window.setInterval(beat,12000)
  window.addEventListener('beforeunload',warn)
})
onUnmounted(()=>{
  alive=false;clearTimeout(timer);clearInterval(heartbeat)
  window.removeEventListener('beforeunload',warn)
  void api(url+'/readers','DELETE',{connection_id}).catch(()=>{})
  doc.destroy()
})
</script>

<template>
  <section class="studio" @keydown.capture="shortcut">
    <header>
      <button @click="close" :disabled="saving">← 空间</button>
      <h2 :title="item.title">{{ item.title }}</h2>
      <small class="readers" :title="names.join('、')">参与者 {{ names.length }} · {{ names.join('、') }}</small>
      <small role="status">{{ !ready?'载入中':saving?'保存中':dirty?'未保存':!online?'离线':`已保存 · R${revision}` }}</small>
      <button class="save" :disabled="!ready || saving" @click="save">保存</button>
    </header>
    <div v-if="syncError || saveError || !online" role="alert">{{ saveError || syncError || '已离线，更改暂留当前页面，重连后同步' }} <button @click="sync">重试</button></div>
    <component v-if="ready" :is="editors[item.kind]" :doc="doc" />
  </section>
</template>

<style scoped>
.studio{height:100%;min-width:0;display:flex;flex-direction:column;overflow:hidden;background:#f3f5f0}
header{display:flex;align-items:center;gap:14px;padding:12px 18px;border-bottom:1px solid var(--line);background:var(--paper)}
h2,.readers{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}h2{flex:1;font-size:18px;margin:0}.readers{max-width:34%}small{color:var(--muted)}button{font-size:13px}.save{background:var(--accent);color:white}div[role=alert]{background:#fff1cf;padding:6px 14px;color:#754811;overflow-wrap:anywhere}
@media(max-width:700px){header{gap:6px;flex-wrap:wrap;padding:8px}h2{font-size:15px}.readers{order:5;max-width:100%;width:100%}}
</style>
