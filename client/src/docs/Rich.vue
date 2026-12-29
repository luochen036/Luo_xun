<script setup lang="ts">
import { computed, toRaw } from 'vue'
import type * as Y from 'yjs'
import { EditorContent, useEditor } from '@tiptap/vue-3'
import StarterKit from '@tiptap/starter-kit'
import Collaboration from '@tiptap/extension-collaboration'
import { TextStyleKit } from '@tiptap/extension-text-style'
import TextAlign from '@tiptap/extension-text-align'
import Highlight from '@tiptap/extension-highlight'
import { TableKit } from '@tiptap/extension-table'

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
  extensions: [
    StarterKit.configure({ undoRedo:false, link:false, heading:{ levels:[1,2,3] } }),
    Collaboration.configure({ document:toRaw(props.doc) }),
    TextStyleKit.configure({ backgroundColor:false }),
    TextAlign.configure({ types:['heading','paragraph'], defaultAlignment:'left' }),
    Highlight, TableKit.configure({ table:{ resizable:true, cellMinWidth:56 } }),
  ],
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
        <label class="color" title="文字颜色" :style="{borderBottomColor:style.color || '#194d40'}">A<input type="color" aria-label="文字颜色" :value="style.color || '#194d40'" @change="editor.chain().focus().setColor(value($event)).run()"></label>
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
.rich{display:flex;flex:1;flex-direction:column;min-width:0;min-height:0;color:var(--ink);background:var(--paper);container-type:inline-size}
.tools,.table-tools,.tools>div,footer{display:flex;align-items:center;gap:3px}
.tools,.table-tools{padding:8px 14px;border-block:1px solid var(--line);flex-wrap:wrap;gap:6px;max-height:35%;overflow:auto;flex:none}
.tools>div:not(:last-child){padding-right:6px;border-right:1px solid var(--line)}
button,select,.color{font:13px/1.2 'Microsoft YaHei UI','PingFang SC',sans-serif;color:inherit;background:transparent;border:1px solid transparent;border-radius:5px;padding:4px 6px;min-width:30px;height:31px;display:inline-grid;place-items:center;white-space:nowrap}
select{border-color:var(--line);background:white;padding-inline:4px;cursor:pointer}
button:hover:not(:disabled),.color:hover{background:#e9eee7;border-color:#bdd2c5}button[aria-pressed=true]{background:#d9ebde;color:#0c5744;box-shadow:inset 0 -2px var(--accent)}button:disabled{opacity:.4}
.bold,.italic,.underline,.strike,.color{font:17px Georgia,serif}.bold{font-weight:bold}.italic{font-style:italic}.underline{text-decoration:underline}.strike{text-decoration:line-through}.color{position:relative;border-bottom:3px solid;border-radius:3px}.color:focus-within{outline:2px solid var(--accent)}.color input{position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer;padding:0}
mark,.page :deep(mark){background:#ffed9a;color:inherit}.table-tools{background:#edf4ec;border-top:none;padding-block:4px}.danger{color:#9b4126}
.desk{overflow:auto;flex:1;min-height:0;padding:24px;background:#e9ede8}.page{max-width:810px;min-height:100%;margin:auto;display:flex;box-shadow:0 1px 5px #1634271a;background:white}
.page :deep(.tiptap){width:100%;min-width:0;padding:clamp(24px,7cqw,72px);outline:0;cursor:text;color:#1e2d28;font:16px/1.75 'Microsoft YaHei','PingFang SC',sans-serif;overflow-wrap:anywhere}
.page :deep(.tiptap p){margin:0 0 .7em}.page :deep(.tiptap > :first-child){margin-top:0}.page :deep(.tiptap h1),.page :deep(.tiptap h2),.page :deep(.tiptap h3){line-height:1.35;margin:1.2em 0 .5em;color:#113e33}
.page :deep(blockquote){margin:1em 0;border-left:3px solid #8ab39e;padding-left:1em;color:#476357}.page :deep(pre){background:#f1f5f1;padding:12px;white-space:pre-wrap}.page :deep(.tableWrapper){overflow:auto;margin:1em 0}.page :deep(table){table-layout:fixed;border-collapse:collapse;width:100%}.page :deep(td),.page :deep(th){position:relative;vertical-align:top;border:1px solid #afc2b9;padding:6px 10px}.page :deep(th){background:#edf4ee;text-align:left}.page :deep(.tiptap td p),.page :deep(.tiptap th p){margin:0}.page :deep(.selectedCell){background:#cee5d5}.page :deep(.column-resize-handle){position:absolute;top:0;bottom:0;right:-2px;width:4px;background:var(--accent);pointer-events:none}.page :deep(.resize-cursor){cursor:col-resize}
footer{justify-content:space-between;border-top:1px solid var(--line);padding:6px 14px;color:var(--muted);font-size:12px}
@container(max-width:670px){.desk{padding:8px}.tools,.table-tools{flex-wrap:nowrap;overflow-x:auto;padding:6px;max-height:none}.tools>div,.table-tools button{flex:none}button,select,.color{height:36px;min-width:34px}.page :deep(.tiptap){padding:18px}footer span+span{display:none}}
</style>
