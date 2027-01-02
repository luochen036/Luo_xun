<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { basicSetup } from 'codemirror'
import { markdown } from '@codemirror/lang-markdown'
import { EditorView, keymap, placeholder } from '@codemirror/view'
import { Prec } from '@codemirror/state'
import { yCollab, yUndoManagerKeymap } from 'y-codemirror.next'
import * as Y from 'yjs'
import MarkdownIt from 'markdown-it'

const props = defineProps<{ doc: Y.Doc }>()
const text = props.doc.getText('markdown')
const undo = new Y.UndoManager(text)
const host = ref<HTMLElement>()
let view: EditorView | undefined
const source = ref(text.toString())
const modes = ['编辑', '分栏', '预览'] as const
const mode = ref<typeof modes[number]>(window.innerWidth < 760 ? '编辑' : '分栏')
const parser = new MarkdownIt({ html: false, linkify: false, breaks: true }).disable('image')
parser.validateLink = href => /^https?:\/\//i.test(href)
parser.renderer.rules.link_open = (tokens, i, options, _env, self) => {
  tokens[i].attrSet('target', '_blank')
  tokens[i].attrSet('rel', 'noopener noreferrer')
  return self.renderToken(tokens, i, options)
}
const preview = computed(() => parser.render(source.value))
const formats = [
  ['一级标题', 'H1', '# '], ['二级标题', 'H2', '## '], ['三级标题', 'H3', '### '],
  ['加粗', 'B', '**', '**'], ['斜体', 'I', '*', '*'], ['删除线', 'S', '~~', '~~'],
  ['无序列表', '• 列表', '- '], ['有序列表', '1. 列表', '1. '], ['引用', '❝ 引用', '> '],
  ['行内代码', '<>', '`', '`'], ['代码块', '代码块', '```\n', '\n```'], ['链接', '链接', '[', '](https://)'],
  ['表格', '表格', '| 项目 | 数值 |\n| --- | --- |\n| ', ' | 0 |\n']
]
function format([label, , left, right]: string[]) {
  if (!view) return
  const { doc, selection } = view.state
  let { from, to } = selection.main
  let insert: string, anchor: number, head: number
  if (!right) {
    const first = doc.lineAt(from), last = doc.lineAt(Math.max(from, to - 1))
    from = first.from; to = last.to
    const lines = doc.sliceString(from, to).split('\n')
    const prefix = (i: number) => left === '1. ' ? `${i + 1}. ` : left
    const remove = lines.every((line, i) => line.startsWith(prefix(i)))
    insert = lines.map((line, i) => remove ? line.slice(prefix(i).length) : prefix(i) + line.replace(/^(?:#{1,6}|[-+*]|\d+\.|>)\s+/, '')).join('\n')
    anchor = head = from + insert.length
  } else {
    const block = label === '代码块' || label === '表格'
    const selected = doc.sliceString(from, to)
    const value = selected || (label === '链接' ? '链接文字' : label === '表格' ? '名称' : '内容')
    if (!block && left === right && from >= left.length && doc.sliceString(from-left.length, from) === left && doc.sliceString(to, to+right.length) === right) {
      from -= left.length; to += right.length
      insert = selected; anchor = from; head = from + selected.length
    } else {
      const before = block && doc.lineAt(from).from !== from ? '\n' : ''
      const after = block && doc.lineAt(to).to !== to ? '\n' : ''
      insert = before + left + value + right + after
      anchor = from + before.length + left.length; head = anchor + value.length
      if (label === '链接' && selected) { anchor = head + 2; head = anchor + 8 }
    }
  }
  undo.stopCapturing()
  view.dispatch({ changes: { from, to, insert }, selection: { anchor, head }, scrollIntoView: true })
  undo.stopCapturing()
  view.focus()
}
function exportMarkdown() {
  const a = document.createElement('a')
  const title = source.value.match(/^#\s+(.+)$/m)?.[1]?.trim() || '洛讯笔记'
  a.download = title.replace(/[\\/:*?"<>|\x00-\x1f]/g, '_').slice(0, 80) + '.md'
  a.href = URL.createObjectURL(new Blob([source.value], { type: 'text/markdown;charset=utf-8' }))
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 30000)
}
async function switchMode(next: typeof modes[number]) {
  mode.value = next
  await nextTick()
  view?.requestMeasure()
}
onMounted(() => {
  view = new EditorView({
    parent: host.value, doc: text.toString(),
    extensions: [
      Prec.highest(keymap.of([...yUndoManagerKeymap,
        { key: 'Mod-b', run: () => { format(formats[3]); return true } },
        { key: 'Mod-i', run: () => { format(formats[4]); return true } }
      ])),
      basicSetup, markdown(), EditorView.lineWrapping, placeholder('用 # 写标题，或直接开始记录…'),
      EditorView.contentAttributes.of({ 'aria-label': 'Markdown 源码' }),
      yCollab(text, null, { undoManager: undo }),
      EditorView.updateListener.of(update => { if (update.docChanged) source.value = update.state.doc.toString() })
    ]
  })
})
onBeforeUnmount(() => { view?.destroy(); undo.destroy() })
</script>

<template>
  <section class="md-workbench" aria-label="Markdown 编辑器">
    <div class="md-bar">
      <div class="md-tools" role="group" aria-label="Markdown 格式" v-show="mode !== '预览'">
        <button title="撤销" aria-label="撤销" @click="undo.undo()">↶</button>
        <button title="重做" aria-label="重做" @click="undo.redo()">↷</button>
        <button v-for="tool in formats" :key="tool[0]" :aria-label="tool[0]" :title="tool[0]" @mousedown.prevent @click="format(tool)">{{ tool[1] }}</button>
      </div>
      <div class="md-modes"><button v-for="m in modes" :key="m" :aria-pressed="mode===m" @click="switchMode(m)">{{ m }}</button></div>
      <button class="md-export" @click="exportMarkdown">导出 .md</button>
    </div>
    <div class="md-panes" :class="{ split: mode === '分栏' }">
      <div class="md-source" v-show="mode !== '预览'" ref="host"></div>
      <article v-show="mode !== '编辑'" class="md-preview" aria-label="Markdown 预览">
        <div v-if="source" v-html="preview"></div>
        <p v-else class="hint">预览会随正文同步更新</p>
      </article>
    </div>
    <div class="md-foot">Markdown · {{ source.length }} 字符 <span>UTF-8</span></div>
  </section>
</template>

<style scoped>
.md-workbench { display: flex; flex-direction: column; flex: 1; min-width: 0; min-height: 0; overflow: hidden; background: var(--panel); color: var(--ink); container-type: inline-size; }
.md-bar, .md-tools, .md-modes, .md-foot { display: flex; align-items: center; gap: 3px; }
.md-bar { flex-wrap: wrap; gap: 10px; padding: 9px 11px; border-block: 1px solid var(--line); background: var(--panel); }
.md-tools { flex: 1 1 340px; overflow: auto; scrollbar-width: thin; }
button { min-width: 31px; padding: 6px 9px; border: 0; border-radius: 6px; background: transparent; color: var(--ink); font-size: 13px; white-space: nowrap; }
button:hover:not(:disabled) { border-color: transparent; background: var(--hover-bg); }
button[aria-label=加粗] { font-weight: bold; }
button[aria-label=斜体] { font: italic 16px Georgia, serif; }
button[aria-label=删除线] { text-decoration: line-through; }
.md-modes { margin-left: auto; padding: 3px; border: 1px solid var(--line-soft); border-radius: 9px; background: var(--paper-tint); }
.md-modes [aria-pressed=true], .md-export { background: var(--accent); color: var(--accent-contrast); font-weight: 600; }
.md-modes [aria-pressed=true]:hover:not(:disabled) { background: var(--accent); }
.md-export:hover:not(:disabled) { background: var(--accent-strong); }
.md-panes { display: flex; flex: 1; min-height: 0; overflow: hidden; }
.md-source, .md-preview { flex: 1; min-width: 0; min-height: 0; overflow: auto; }
.md-source :deep(.cm-editor) { height: 100%; background: var(--doc-paper); color: var(--doc-ink); font: 14px/1.85 var(--font-mono); }
.md-source :deep(.cm-scroller) { overflow: auto; line-height: 1.85; }
.md-source :deep(.cm-content) { padding: 20px 14px; caret-color: #173a58; }
.md-source :deep(.cm-gutters) { border: 0; background: #eff5fb; color: #7891a8; }
.md-source :deep(.cm-activeLine), .md-source :deep(.cm-activeLineGutter) { background: rgba(19, 103, 166, .06); }
.md-source :deep(.cm-focused) { outline: none; }
.md-source :deep(.cm-placeholder) { color: #8ca2b5; }
.md-preview { background: var(--md-preview-bg); color: var(--md-preview-ink); line-height: 1.85; overflow-wrap: anywhere; }
.split .md-preview { border-left: 1px solid var(--line); }
.md-preview > div, .hint { max-width: 800px; margin: auto; padding: clamp(18px, 3cqw, 44px); }
.md-preview :deep(h1), .md-preview :deep(h2) { margin: 1.1em 0 .5em; color: #14324d; font-family: var(--font-display); line-height: 1.4; }
.md-preview :deep(h1) { padding-bottom: .5em; border-bottom: 1px solid #dce8f1; }
.md-preview :deep(div > :first-child) { margin-top: 0; }
.md-preview :deep(blockquote) { margin: 1em 0; padding: 2px 16px; border-left: 3px solid #5c9cca; background: #eff6fc; color: #486782; }
.md-preview :deep(a) { color: #1367a6; }
.md-preview :deep(code) { padding: 2px 4px; border-radius: 4px; background: #eaf2f9; color: #173a58; font: .92em/1.65 var(--font-mono); }
.md-preview :deep(pre) { padding: 14px; overflow: auto; border-radius: 8px; background: #0c334f; color: #e8f5ff; }
.md-preview :deep(pre code) { background: none; color: inherit; }
.md-preview :deep(table) { border-collapse: collapse; }
.md-preview :deep(:is(th, td)) { padding: 6px 12px; border: 1px solid #c4d6e5; }
.md-preview :deep(th) { background: #edf4fa; }
.md-foot, .hint { color: var(--muted); font-size: 12px; }
.md-foot { justify-content: space-between; padding: 6px 13px; border-top: 1px solid var(--line); background: var(--panel); }
@container (max-width: 680px) {
  .md-panes { flex-direction: column; }
  .split .md-preview { border-top: 1px solid var(--line); border-left: 0; }
  .md-tools { flex-basis: 100%; }
  .md-bar { gap: 4px; }
  button { min-height: 36px; }
  .md-source :deep(.cm-content) { font-size: 16px; }
}
</style>
