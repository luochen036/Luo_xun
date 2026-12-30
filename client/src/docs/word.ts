import type { JSONContent } from '@tiptap/vue-3'
import { AlignmentType, Document, HeadingLevel, LevelFormat, Packer, Paragraph, Table, TableCell, TableRow, TextRun, WidthType } from 'docx'

function run(node: JSONContent) {
  if (node.type === 'hardBreak') return new TextRun({ break: 1 })
  const mark = (name: string) => node.marks?.find(m => m.type === name)
  const style = mark('textStyle')?.attrs ?? {}
  const font = style.fontFamily || (mark('code') ? 'Consolas' : 'Microsoft YaHei')
  const size = parseFloat(style.fontSize)
  // Chromium serializes a picked hex color as rgb() on some editing paths.
  const color = document.createElement('canvas').getContext('2d')!
  if (style.color) color.fillStyle = style.color
  return new TextRun({ text: node.text ?? '', bold: !!mark('bold'), italics: !!mark('italic'),
    strike: !!mark('strike'), underline: mark('underline') ? {} : undefined,
    highlight: mark('highlight') ? 'yellow' : undefined,
    font: { ascii: font, hAnsi: font, eastAsia: font }, size: size ? Math.round(size * 2) : undefined,
    color: style.color ? String(color.fillStyle).slice(1) : undefined })
}

export function wordFile(title: string, root: JSONContent) {
  const lists: string[] = []
  const headings = [HeadingLevel.HEADING_1, HeadingLevel.HEADING_2, HeadingLevel.HEADING_3]
  function blocks(parent: JSONContent, depth = 0, list = ''): (Paragraph | Table)[] {
    const result: (Paragraph | Table)[] = []
    for (const n of parent.content ?? []) {
      const children = n.content ?? []
      if (n.type === 'table') {
        result.push(new Table({ width: { size: 100, type: WidthType.PERCENTAGE },
          rows: children.map(row => new TableRow({ children: (row.content ?? []).map(cell => new TableCell({
            children: blocks(cell), columnSpan: cell.attrs?.colspan, rowSpan: cell.attrs?.rowspan,
            shading: cell.type === 'tableHeader' ? { fill: 'E3EFE9' } : undefined,
          })) })) }))
      } else if (n.type === 'orderedList' || n.type === 'bulletList') {
        const ref = n.type === 'orderedList' ? `list${lists.length}` : 'bullet'
        if (ref !== 'bullet') lists.push(ref)
        for (const item of children) result.push(...blocks(item, depth + 1, ref))
      } else if (n.type === 'blockquote') result.push(...blocks(n, depth + 1))
      else {
        const level = Math.min(8, Math.max(0, depth - 1))
        result.push(new Paragraph({
          heading: n.type === 'heading' ? headings[n.attrs?.level - 1] : undefined,
          alignment: n.attrs?.textAlign === 'justify' ? AlignmentType.JUSTIFIED : n.attrs?.textAlign,
          bullet: list === 'bullet' ? { level } : undefined,
          numbering: list && list !== 'bullet' ? { reference: list, level } : undefined,
          indent: !list && depth ? { left: depth * 360 } : undefined,
          children: n.type === 'codeBlock' ? children.flatMap(c => (c.text ?? '').split('\n').map((text,i) =>
            new TextRun({ text, break: i ? 1 : undefined, font: 'Consolas' }))) : children.map(run),
        }))
        list = ''
      }
    }
    return result
  }
  const children = blocks(root)
  return Packer.toBlob(new Document({ title, sections: [{ children }],
    numbering: { config: lists.map(reference => ({ reference, levels: Array.from({length:9}, (_,level) => ({
      level, format: LevelFormat.DECIMAL, text: `%${level+1}.`, alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 720 * (level+1), hanging: 360 } } },
    })) })) },
  }))
}
