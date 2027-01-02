<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import * as Y from 'yjs'
import { ROOT, W, H, palette, nodeText, nodeColor, resolveTree, sceneNodes } from './mindmap'

const props = defineProps<{ doc: Y.Doc }>()
const map = props.doc.getMap<unknown>('mindmap')
const root = ROOT
const board = ref<HTMLDivElement>(), input = ref<HTMLInputElement>()
const active = ref(root), collapsed = ref(new Set<string>()), tick = ref(0)
const zoom = ref(1), pan = ref({x: 48, y: 120}), hint = ref('')
const undo = new Y.UndoManager(map, { captureTransaction: tr => tr.local })
const canUndo = computed(() => { tick.value; return undo.undoStack.length > 0 })
const canRedo = computed(() => { tick.value; return undo.redoStack.length > 0 })
const layout = computed(() => { tick.value; return map.get('layout') === 'down' ? 'down' : 'right' })
const text = (id:string) => nodeText(map, id)
const color = (id:string) => nodeColor(map, id)
// Keep structure and styling on separate keys. No writes are needed for an empty document.
const tree = computed(() => {
  tick.value
  return resolveTree(map)
})
function branch(id:string) {
  const nodes = [id]
  for (const node of nodes) nodes.push(...(tree.value.children.get(node) ?? []))
  return nodes
}
const scene = computed(() => {
  tick.value
  return sceneNodes(map, collapsed.value)
})
const selected = computed(() => scene.value.nodes.find(n => n.id === active.value) ?? scene.value.nodes[0])
function fit() {
  const el = board.value
  if (!el?.clientWidth) return
  const {nodes} = scene.value
  const xs = nodes.map(n=>n.x), ys = nodes.map(n=>n.y)
  const left = Math.min(...xs), top = Math.min(...ys)
  const width = Math.max(...xs)-left+W, height = Math.max(...ys)-top+H
  zoom.value = Math.max(.2, Math.min(1, (el.clientWidth-72)/width, (el.clientHeight-72)/height))
  pan.value = {x:(el.clientWidth-width*zoom.value)/2-left*zoom.value, y:(el.clientHeight-height*zoom.value)/2-top*zoom.value}
}
function scale(factor:number, x=(board.value?.clientWidth ?? 0)/2, y=(board.value?.clientHeight ?? 0)/2) {
  const next = Math.max(.2, Math.min(2, zoom.value*factor))
  pan.value = {x:x-(x-pan.value.x)*next/zoom.value, y:y-(y-pan.value.y)*next/zoom.value}
  zoom.value = next
}
function wheel(e:WheelEvent) {
  const rect = board.value!.getBoundingClientRect()
  scale(e.deltaY < 0 ? 1.12 : 1/1.12, e.clientX-rect.left, e.clientY-rect.top)
}
function focusText() { nextTick(() => { input.value?.focus(); input.value?.select() }) }
function add(peer=false) {
  const parent = peer ? tree.value.parents.get(active.value) : active.value
  if (!parent) return
  const id = crypto.randomUUID()
  collapsed.value.delete(parent)
  undo.stopCapturing()
  props.doc.transact(() => {
    map.set(`parent:${id}`,parent)
    const count = tree.value.children.get(parent)?.length ?? 0
    map.set(`color:${id}`, parent === root ? palette[(count+1)%palette.length][1] : color(parent))
  })
  undo.stopCapturing()
  active.value=id
  fit(); focusText()
}
function remove() {
  const id = active.value
  if (id === root) return
  const ids = branch(id)
  if (!confirm(`删除「${text(id)}」及其分支（共 ${ids.length} 个主题）？`)) return
  active.value = tree.value.parents.get(id) ?? root
  undo.stopCapturing()
  props.doc.transact(() => {
    for (const key of ids) for (const field of ['parent','text','color','bold']) map.delete(`${field}:${key}`)
  })
  undo.stopCapturing()
  fit()
}
function edit(e:Event) {
  if ((e as InputEvent).isComposing || e.target !== input.value || !input.value) return
  map.set('text:'+active.value,input.value.value)
}
function toggle(id:string) {
  active.value=id
  if (collapsed.value.has(id)) collapsed.value.delete(id)
  else collapsed.value.add(id)
  fit()
}
const target = ref('')
let drag: {pointer:number; x:number; y:number; start:{x:number;y:number}; node?:string; moved:boolean} | undefined
function start(e:PointerEvent,node?:string) {
  if (e.button!==0 || drag) return
  if (node) active.value=node
  hint.value=''
  drag={pointer:e.pointerId,x:e.clientX,y:e.clientY,start:pan.value,node:node===root?undefined:node,moved:false}
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}
function move(e:PointerEvent) {
  if (drag?.pointer!==e.pointerId) return
  const dx=e.clientX-drag.x, dy=e.clientY-drag.y
  if (!drag.moved && Math.hypot(dx,dy)<5) return
  drag.moved=true
  if (!drag.node) pan.value={x:drag.start.x+dx,y:drag.start.y+dy}
  else {
    const hit = document.elementFromPoint(e.clientX,e.clientY)?.closest<HTMLElement>('.mind-node')
    target.value=hit?.dataset.node ?? ''
    hint.value=target.value ? `松开移至「${text(target.value)}」下` : '拖到新的父主题上'
  }
}
function end(e:PointerEvent) {
  if (drag?.pointer!==e.pointerId) return
  const id=drag.node, parent=target.value
  drag=undefined; target.value=hint.value=''
  if (e.type!=='pointerup' || !id || !parent || !tree.value.parents.has(id) || !tree.value.children.has(parent)) return
  if (branch(id).includes(parent)) { hint.value='不能移到自身或下级主题'; return }
  collapsed.value.delete(parent)
  map.set(`parent:${id}`,parent)
  active.value=id; fit()
}
function update() {
  tick.value++
  if (!scene.value.positions.has(active.value)) active.value=root
}
map.observe(update)
undo.on('stack-item-added',update)
undo.on('stack-item-popped',update)
onMounted(fit)
onBeforeUnmount(() => { map.unobserve(update); undo.destroy() })
</script>

<template>
  <section class="mind-map" aria-label="思维导图">
    <div class="tools">
      <button class="add" aria-label="子主题" @click="add()">＋ 子主题</button>
      <button :disabled="active===root" @click="add(true)">同级主题</button>
      <button :disabled="active===root" class="delete" @click="remove">删除分支</button>
      <select aria-label="导图布局" :value="layout" @change="map.set('layout',($event.target as HTMLSelectElement).value);fit()">
        <option value="right">向右展开</option><option value="down">向下展开</option>
      </select>
      <button :disabled="!canUndo" @click="undo.undo();fit()">撤销</button>
      <button :disabled="!canRedo" @click="undo.redo();fit()">重做</button>
    </div>
    <div class="properties">
      <input ref="input" :key="active" :value="selected.label" maxlength="120" aria-label="主题文字" placeholder="输入主题文字" @input="edit" @compositionend="edit" @keydown.enter="!$event.isComposing && input?.blur()">
      <button class="bold" :aria-pressed="selected.bold" aria-label="加粗主题" @click="map.set('bold:'+active,!selected.bold)">B</button>
      <button v-for="[title,hex] in palette" :key="hex" class="swatch" :style="{background:hex,color:hex}" :title="title" :aria-label="title" :aria-pressed="selected.color===hex" @click="map.set('color:'+active,hex)"/>
    </div>
    <div ref="board" class="board" @pointerdown="start($event)" @pointermove="move" @pointerup="end" @pointercancel="end" @wheel.prevent="wheel">
      <div class="plane" :style="{transform:`translate(${pan.x}px,${pan.y}px) scale(${zoom})`}">
        <svg width="1" height="1" aria-hidden="true"><path v-for="n in scene.nodes" :key="n.id" :d="n.line" :stroke="n.color" fill="none" stroke-width="2" opacity=".56"/></svg>
        <div v-for="n in scene.nodes" :key="n.id" class="node" :style="{left:n.x+'px',top:n.y+'px',width:W+'px',height:H+'px','--tone':n.color}">
          <button class="mind-node" :class="{selected:n.id===active,main:n.id===root,heavy:n.bold,drop:target===n.id}" :title="n.label" :data-node="n.id" :aria-pressed="n.id===active" @pointerdown.stop="start($event,n.id)" @click="active=n.id" @dblclick="focusText" @keydown.enter.prevent="active=n.id;focusText()" @keydown.delete="active=n.id;remove()"><span>{{n.label || '未命名主题'}}</span></button>
          <button v-if="n.children" class="fold" :aria-label="collapsed.has(n.id)?'展开分支':'折叠分支'" @pointerdown.stop @click="toggle(n.id)">{{collapsed.has(n.id)?'+'+n.children:'−'}}</button>
        </div>
      </div>
    </div>
    <footer><small>{{hint || `${tree.children.size} 个主题 · 双击改名，拖到其他主题下移动分支`}}</small><button aria-label="缩小" @click="scale(.8)">−</button>{{Math.round(zoom*100)}}%<button aria-label="放大" @click="scale(1.25)">＋</button><button @click="fit">适应画布</button></footer>
  </section>
</template>

<style scoped>
.mind-map { flex: 1; min-height: 0; min-width: 0; display: flex; flex-direction: column; overflow: auto; background: var(--panel); color: var(--ink); font-size: 14px; }
.tools, .properties, footer { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 10px 14px; border-bottom: 1px solid var(--line); background: var(--panel); }
button, select, input { padding: 7px 10px; border: 1px solid var(--line); border-radius: 9px; background: var(--input-bg); color: var(--ink); font: inherit; white-space: nowrap; }
button:hover:not(:disabled), select:hover, input:hover { border-color: var(--line-strong); }
button:disabled { opacity: .45; }
.add, .bold[aria-pressed=true] { border-color: transparent; background: var(--accent); color: var(--accent-contrast); font-weight: 600; }
.delete { color: var(--danger); }
.properties input { flex: 1; min-width: 110px; }
.bold { font-weight: 800; }
.swatch { width: 23px; height: 23px; padding: 0; border: 2px solid var(--paper); border-radius: 50%; }
.swatch[aria-pressed=true] { outline: 2px solid currentColor; outline-offset: 2px; }
.board { flex: 1; min-height: 210px; position: relative; overflow: hidden; touch-action: none; user-select: none; cursor: grab; background-color: var(--bg-deep); background-image: var(--bg-pattern), var(--bg-image); background-size: var(--bg-size), auto, auto, auto; background-repeat: repeat, no-repeat, no-repeat; }
.board:active { cursor: grabbing; }
.plane, .node, svg { position: absolute; top: 0; left: 0; transform-origin: 0 0; }
svg { overflow: visible; pointer-events: none; }
.mind-node { width: 100%; height: 100%; padding: 6px 13px; border: 1px solid var(--tone); border-radius: 15px; background: var(--doc-paper); color: var(--tone); box-shadow: 0 6px 16px rgba(5, 25, 48, .12); font-size: 15px; }
.mind-node:hover:not(:disabled) { border-color: var(--tone); background: var(--doc-paper); }
.mind-node span { display: -webkit-box; overflow: hidden; -webkit-box-orient: vertical; -webkit-line-clamp: 2; white-space: normal; overflow-wrap: anywhere; }
.main { background: var(--tone); color: #ffffff; font-size: 17px; font-weight: 600; }
.main:hover:not(:disabled) { background: var(--tone); }
.heavy { font-weight: 800; }
.selected { outline: 3px solid color-mix(in srgb, var(--tone) 34%, transparent); outline-offset: 3px; }
.drop { outline: 3px dashed var(--tone); }
.fold { position: absolute; right: -12px; top: 18px; min-width: 24px; height: 24px; padding: 0 4px; border: 1px solid var(--tone); border-radius: 14px; background: var(--doc-paper); color: var(--tone); font-size: 12px; }
footer { border-top: 1px solid var(--line); border-bottom: none; font-size: 13px; }
small { margin-right: auto; color: var(--muted); font-size: 12px; }
</style>
