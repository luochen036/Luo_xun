import { Editor } from '@tiptap/vue-3'
import * as Y from 'yjs'
import MarkdownIt from 'markdown-it'
import { richExtensions } from './rich'
import { mindmapSVG } from './mindmap'
import { saveBlob } from '../files/transfer'

// Headless editor: serializes a Y.Doc (live or historical snapshot) to HTML without mounting UI.
export function richHTML(doc: Y.Doc): string {
  const editor = new Editor({ extensions: richExtensions(doc) })
  const html = editor.getHTML()
  editor.destroy()
  return html
}

function esc(text: string): string {
  return text.replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!))
}

export function richDocument(title: string, body: string): string {
  return [
    '<!doctype html>', '<html lang="zh-CN">', '<head>', '<meta charset="utf-8">',
    `<title>${esc(title)}</title>`,
    '<style>',
    "body{margin:0;background:#f2f4f1;color:#1e2d28;font:16px/1.75 'Microsoft YaHei','PingFang SC',sans-serif}",
    'main{max-width:810px;margin:24px auto;padding:clamp(24px,6vw,72px);background:#fff;box-shadow:0 1px 5px #1634271a;overflow-wrap:anywhere}',
    'h1,h2,h3{line-height:1.35;color:#113e33}p{margin:0 0 .7em}',
    'blockquote{margin:1em 0;border-left:3px solid #8ab39e;padding-left:1em;color:#476357}',
    'pre{background:#f1f5f1;padding:12px;white-space:pre-wrap}',
    'table{border-collapse:collapse;width:100%}td,th{border:1px solid #afc2b9;padding:6px 10px;vertical-align:top}th{background:#edf4ee;text-align:left}',
    'mark{background:#ffed9a}',
    '</style>', '</head>', '<body>', `<main>${body}</main>`, '</body>', '</html>',
  ].join('\n')
}

export function markdownText(doc: Y.Doc): string {
  return doc.getText('markdown').toString()
}

const parser = new MarkdownIt({ html: false, linkify: false, breaks: true }).disable('image')
parser.validateLink = href => /^https?:\/\//i.test(href)
parser.renderer.rules.link_open = (tokens, i, options, _env, self) => {
  tokens[i].attrSet('target', '_blank')
  tokens[i].attrSet('rel', 'noopener noreferrer')
  return self.renderToken(tokens, i, options)
}
export function renderMarkdown(source: string): string {
  return parser.render(source)
}

export function mapSVG(doc: Y.Doc): string {
  return mindmapSVG(doc.getMap<unknown>('mindmap'))
}

export function safeName(title: string): string {
  return (title || '洛讯文档').replace(/[\\/:*?"<>|\x00-\x1f]/g, '_').slice(0, 80)
}

export async function exportDoc(kind: 'rich' | 'markdown' | 'map', title: string, doc: Y.Doc) {
  const name = safeName(title)
  if (kind === 'rich') {
    const editor = new Editor({ extensions: richExtensions(doc), editable: false })
    const content = editor.getJSON()
    editor.destroy()
    const { wordFile } = await import('./word')
    saveBlob(await wordFile(title, content), name + '.docx')
  }
  else if (kind === 'markdown') saveBlob(new Blob([markdownText(doc)], { type: 'text/markdown;charset=utf-8' }), name + '.md')
  else saveBlob(new Blob([mapSVG(doc)], { type: 'image/svg+xml;charset=utf-8' }), name + '.svg')
}
