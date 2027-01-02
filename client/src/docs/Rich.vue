<script setup lang="ts">
import { computed, toRaw } from 'vue'
import type * as Y from 'yjs'
import { EditorContent, useEditor } from '@tiptap/vue-3'
import { richExtensions } from './rich'

const props = defineProps<{ doc: Y.Doc }>()
const fonts = [['', '默认字体'], ['Microsoft YaHei', '微软雅黑'], ['SimSun', '宋体'], ['KaiTi', '楷体'], ['FangSong', '仿宋'], ['Georgia', 'Georgia'], ['Consolas', 'Consolas']]
const alignments = [
  ['left', '左对齐', 'M3 5h18M3 10h12M3 15h18M3 20h10'],
  ['center', '居中', 'M3 5h18M6 10h12M3 15h18M7 20h10'],
  ['right', '右对齐', 'M3 5h18M9 10h12M3 15h18M11 20h10'],
  ['justify', '两端对齐', 'M3 5h18M3 10h18M3 15h18M3 20h18'],
]
const marks = [['bold','加粗','B'], ['italic','斜体','I'], ['underline','下划线','U'], ['strike','删除线','S']] as const

// Parse clipboard markup in an inert template; retain document structure, not external assets or inline styles.
function paste(html: string) {
  const template = document.createElement('template')
  template.innerHTML = html
  for (const el of template.content.querySelectorAll('*')) {
    if (/^(SCRIPT|STYLE|SVG|MATH|TEMPLATE|IFRAME|OBJECT|EMBED|LINK|META|IMG|VIDEO|AUDIO|SOURCE)$/i.test(el.tagName)) el.remove()
    else for (const attr of Array.from(el.attributes)) el.removeAttribute(attr.name)
  }
  return template.innerHTML
}
const editor = useEditor({
  extensions: richExtensions(toRaw(props.doc)),
  editorProps: {
    attributes: { 'aria-label':'文档正文', role:'textbox', 'aria-multiline':'true', spellcheck:'false' },
    transformPastedHTML:paste,
    handleDrop: (_view, event) => !!event.dataTransfer?.files.length,
  },
})
const style = computed(() => editor.value?.getAttributes('textStyle') ?? {})
const count = computed(() => editor.value?.getText().replace(/\s/g,'').length ?? 0)
const value = (e: Event) => (e.target as HTMLInputElement).value
function paragraph(e: Event) {
  const level = Number(value(e)) as 0|1|2|3
  const chain = editor.value?.chain().focus().clearNodes()
  if (level) chain?.setHeading({ level }).run()
  else chain?.setParagraph().run()
}
function font(e: Event, size = false) {
  const chain = editor.value?.chain().focus()
  const selected = value(e)
  if (size) selected ? chain?.setFontSize(selected).run() : chain?.unsetFontSize().run()
  else selected ? chain?.setFontFamily(selected).run() : chain?.unsetFontFamily().run()
}
</script>

<template>
  <section class="rich" v-if="editor">
    <div class="tools" role="group" aria-label="文档格式">
      <div>
        <button aria-label="撤销" title="撤销 (Ctrl+Z)" :disabled="!editor.can().undo()" @click="editor.chain().focus().undo().run()">↶</button>
        <button aria-label="重做" title="重做 (Ctrl+Y)" :disabled="!editor.can().redo()" @click="editor.chain().focus().redo().run()">↷</button>
      </div>
      <div>
        <select aria-label="段落样式" :value="editor.getAttributes('heading').level ?? 0" @change="paragraph">
          <option value="0">正文</option><option v-for="n in 3" :key="n" :value="n">标题 {{ n }}</option>
        </select>
        <select aria-label="字体" :value="style.fontFamily || ''" @change="font($event)">
          <option v-for="[id,label] in fonts" :key="id" :value="id">{{ label }}</option>
        </select>
        <select aria-label="字号" :value="style.fontSize || ''" @change="font($event,true)">
          <option value="">字号</option><option v-for="n in [9,10,10.5,12,14,16,18,20,22,24,28,32,36,48]" :key="n" :value="`${n}pt`">{{ n }} pt</option>
        </select>
      </div>
      <div>
        <button v-for="[mark,label,icon] in marks" :key="mark" :class="mark" :aria-label="label" :title="label" :aria-pressed="editor.isActive(mark)" @mousedown.prevent @click="editor.chain().focus().toggleMark(mark).run()">{{ icon }}</button>
        <label class="color" title="文字颜色" :style="{borderBottomColor:style.color || '#1b3a55'}">A<input type="color" aria-label="文字颜色" :value="style.color || '#1b3a55'" @change="editor.chain().focus().setColor(value($event)).run()"></label>
        <button title="高亮" aria-label="高亮" :aria-pressed="editor.isActive('highlight')" @click="editor.chain().focus().toggleHighlight().run()"><mark>荧</mark></button>
        <button title="清除格式" aria-label="清除格式" @click="editor.chain().focus().unsetAllMarks().clearNodes().run()">清除</button>
      </div>
      <div>
        <button v-for="[id,label,d] in alignments" :key="id" :title="label" :aria-label="label" :aria-pressed="editor.isActive({textAlign:id})" @click="editor.chain().focus().setTextAlign(id).run()">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path :d="d"/></svg>
        </button>
        <button title="项目符号" aria-label="项目符号" :aria-pressed="editor.isActive('bulletList')" @click="editor.chain().focus().toggleBulletList().run()">• 列表</button>
        <button title="编号列表" aria-label="编号列表" :aria-pressed="editor.isActive('orderedList')" @click="editor.chain().focus().toggleOrderedList().run()">1. 编号</button>
        <button title="引用" :aria-pressed="editor.isActive('blockquote')" @click="editor.chain().focus().toggleBlockquote().run()">引用</button>
        <button aria-label="插入表格" title="插入三行三列表格" :disabled="editor.isActive('table')" @click="editor.chain().focus().insertTable({rows:3,cols:3,withHeaderRow:true}).run()">▦ 表格</button>
      </div>
    </div>
    <div v-if="editor.isActive('table')" class="table-tools" aria-label="表格工具" role="group">
      <button @click="editor.chain().focus().addRowAfter().run()">下方插行</button>
      <button @click="editor.chain().focus().addColumnAfter().run()">右侧插列</button>
      <button @click="editor.chain().focus().deleteRow().run()">删行</button>
      <button @click="editor.chain().focus().deleteColumn().run()">删列</button>
      <button :disabled="!editor.can().mergeOrSplit()" @click="editor.chain().focus().mergeOrSplit().run()">合并 / 拆分</button>
      <button @click="editor.chain().focus().toggleHeaderRow().run()">切换表头</button>
      <button class="danger" @click="editor.chain().focus().deleteTable().run()">删除表格</button>
    </div>
    <div class="desk"><EditorContent :editor="editor" class="page" /></div>
    <footer><span>正文 · {{ count.toLocaleString() }} 字</span><span>Ctrl + B 加粗　 Ctrl + I 斜体　 Ctrl + U 下划线</span></footer>
  </section>
</template>

<style scoped>
.rich { display: flex; flex: 1; flex-direction: column; min-width: 0; min-height: 0; color: var(--ink); background: var(--panel); container-type: inline-size; }
.tools, .table-tools, .tools > div, footer { display: flex; align-items: center; gap: 3px; }
.tools, .table-tools { flex: none; flex-wrap: wrap; gap: 6px; max-height: 35%; padding: 8px 14px; overflow: auto; border-block: 1px solid var(--line); background: var(--panel); }
.tools > div:not(:last-child) { padding-right: 6px; border-right: 1px solid var(--line); }
button, select, .color { display: inline-grid; place-items: center; min-width: 31px; height: 32px; padding: 4px 6px; border: 1px solid transparent; border-radius: 6px; background: transparent; color: var(--ink); font: 13px/1.2 var(--font-body); white-space: nowrap; }
select { padding-inline: 6px; border-color: var(--line); background: var(--input-bg); color: var(--ink); cursor: pointer; }
button:hover:not(:disabled), .color:hover { border-color: var(--line-strong); background: var(--hover-bg); }
button[aria-pressed=true] { background: var(--accent-soft); color: var(--accent); box-shadow: inset 0 -2px var(--accent); }
button:disabled { opacity: .4; }
.bold, .italic, .underline, .strike, .color { font: 17px Georgia, serif; }
.bold { font-weight: bold; }
.italic { font-style: italic; }
.underline { text-decoration: underline; }
.strike { text-decoration: line-through; }
.color { position: relative; border-bottom: 3px solid; border-radius: 4px; }
.color:focus-within { outline: 2px solid var(--accent); }
.color input { position: absolute; inset: 0; width: 100%; height: 100%; padding: 0; opacity: 0; cursor: pointer; }
mark, .page :deep(mark) { background: #ffe58a; color: inherit; }
.table-tools { padding-block: 5px; border-top: none; background: var(--paper-tint); }
.danger { color: var(--danger); }
.desk { flex: 1; min-height: 0; padding: 24px; overflow: auto; background-color: var(--bg-deep); background-image: var(--bg-pattern), var(--bg-image); background-size: var(--bg-size), auto, auto, auto; background-repeat: repeat, no-repeat, no-repeat; }
.page { display: flex; max-width: 820px; min-height: 100%; margin: auto; border: 1px solid rgba(12, 40, 67, .08); border-radius: 4px; background: var(--doc-paper); color: var(--doc-ink); box-shadow: 0 12px 38px rgba(4, 23, 44, .16); }
.page :deep(.tiptap) { width: 100%; min-width: 0; padding: clamp(26px, 7cqw, 72px); outline: 0; cursor: text; color: var(--doc-ink); font: 16px/1.8 var(--font-body); overflow-wrap: anywhere; }
.page :deep(.tiptap p) { margin: 0 0 .7em; }
.page :deep(.tiptap > :first-child) { margin-top: 0; }
.page :deep(.tiptap h1), .page :deep(.tiptap h2), .page :deep(.tiptap h3) { margin: 1.2em 0 .5em; color: #14324d; font-family: var(--font-display); line-height: 1.4; }
.page :deep(blockquote) { margin: 1em 0; padding-left: 1em; border-left: 3px solid #7da7c8; color: #486782; }
.page :deep(pre) { padding: 12px; border-radius: 7px; background: #edf4fa; color: #1c3852; white-space: pre-wrap; }
.page :deep(.tableWrapper) { margin: 1em 0; overflow: auto; }
.page :deep(table) { width: 100%; table-layout: fixed; border-collapse: collapse; }
.page :deep(td), .page :deep(th) { position: relative; padding: 6px 10px; border: 1px solid #b5cadb; vertical-align: top; }
.page :deep(th) { background: #edf4fa; text-align: left; }
.page :deep(.tiptap td p), .page :deep(.tiptap th p) { margin: 0; }
.page :deep(.selectedCell) { background: #d5e8f8; }
.page :deep(.column-resize-handle) { position: absolute; top: 0; bottom: 0; right: -2px; width: 4px; background: var(--accent); pointer-events: none; }
.page :deep(.resize-cursor) { cursor: col-resize; }
footer { justify-content: space-between; padding: 6px 14px; border-top: 1px solid var(--line); color: var(--muted); font-size: 12px; }
@container (max-width: 670px) {
  .desk { padding: 10px; }
  .tools, .table-tools { flex-wrap: nowrap; max-height: none; padding: 6px; overflow-x: auto; }
  .tools > div, .table-tools button { flex: none; }
  button, select, .color { min-width: 34px; height: 36px; }
  .page :deep(.tiptap) { padding: 20px; }
  footer span + span { display: none; }
}
</style>
