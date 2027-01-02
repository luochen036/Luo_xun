import * as Y from 'yjs'

export const ROOT = 'root'
export const W = 164, H = 60
export const palette: [string, string][] = [['湖蓝', '#296896'], ['靛蓝', '#4b62a8'], ['琥珀', '#a45e17'], ['丁香', '#73589f'], ['珊瑚', '#b24b51']]

export function nodeText(map: Y.Map<unknown>, id: string): string {
  const value = map.get(`text:${id}`)
  return typeof value === 'string' ? value.slice(0, 120) : id === ROOT ? '中心主题' : '新主题'
}
export function nodeColor(map: Y.Map<unknown>, id: string): string {
  const value = map.get(`color:${id}`)
  return palette.find(p => p[1] === value)?.[1] ?? palette[0][1]
}

export type MindTree = { parents: Map<string, string>; children: Map<string, string[]> }

// Keep structure and styling on separate keys. No writes are needed for an empty document.
export function resolveTree(map: Y.Map<unknown>): MindTree {
  const parents = new Map<string, string>()
  for (const [key, value] of map) {
    if (/^parent:[a-f0-9-]{36}$/.test(key) && typeof value === 'string') parents.set(key.slice(7), value)
  }
  const children = new Map<string, string[]>([[ROOT, []]])
  const ids = Array.from(parents.keys()).sort()
  for (const id of ids) children.set(id, [])
  // Concurrent moves can form a cycle, or a parent can disappear during insertion.
  // Resolve to the same visible tree on every client without writing repairs back.
  const visited = new Set([ROOT])
  for (const id of ids) {
    let node = id
    const chain = new Set<string>()
    while (!visited.has(node)) {
      chain.add(node)
      const parent = parents.get(node)!
      if (!children.has(parent) || chain.has(parent)) { parents.set(node, ROOT); break }
      node = parent
    }
    for (const seen of chain) visited.add(seen)
    children.get(parents.get(id)!)!.push(id)
  }
  return { parents, children }
}

export type MindNode = { id: string; x: number; y: number; line: string; children: number; label: string; color: string; bold: boolean }

export function sceneNodes(map: Y.Map<unknown>, collapsed: Set<string>): { nodes: MindNode[]; positions: Map<string, { x: number; y: number }> } {
  const down = map.get('layout') === 'down'
  const { children, parents } = resolveTree(map)
  const order = [ROOT], depths = new Map([[ROOT, 0]])
  for (const id of order) {
    if (collapsed.has(id)) continue
    for (const child of children.get(id)!) {
      order.push(child)
      depths.set(child, depths.get(id)! + 1)
    }
  }
  const spans = new Map<string, number>(), starts = new Map([[ROOT, 0]])
  for (const id of [...order].reverse()) {
    const count = children.get(id)!.reduce((sum, child) => sum + (spans.get(child) ?? 0), 0)
    spans.set(id, count || 1)
  }
  const positions = new Map<string, { x: number; y: number }>()
  const nodes = order.map(id => {
    const kids = children.get(id)!
    let cursor = starts.get(id)!
    const cross = (cursor + spans.get(id)! / 2 - spans.get(ROOT)! / 2) * (down ? W + 28 : H + 30)
    const along = depths.get(id)! * (down ? H + 66 : W + 80)
    for (const child of kids) { starts.set(child, cursor); cursor += spans.get(child) ?? 0 }
    const x = down ? cross : along, y = down ? along : cross
    const parent = positions.get(parents.get(id)!)
    let line = ''
    if (parent) {
      const a = parent.x + (down ? W / 2 : W), b = parent.y + (down ? H : H / 2)
      const c = x + (down ? W / 2 : 0), d = y + (down ? 0 : H / 2)
      line = down ? `M${a},${b} C${a},${b + 36} ${c},${d - 36} ${c},${d}` : `M${a},${b} C${a + 44},${b} ${c - 44},${d} ${c},${d}`
    }
    positions.set(id, { x, y })
    return { id, x, y, line, children: kids.length, label: nodeText(map, id), color: nodeColor(map, id), bold: map.get(`bold:${id}`) === true }
  })
  return { nodes, positions }
}

function esc(text: string): string {
  return text.replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!))
}

// Standalone SVG of the fully expanded map, used for export and version preview.
export function mindmapSVG(map: Y.Map<unknown>): string {
  const { nodes } = sceneNodes(map, new Set())
  const xs = nodes.map(n => n.x), ys = nodes.map(n => n.y)
  const left = Math.min(...xs) - 40, top = Math.min(...ys) - 40
  const width = Math.max(...xs) + W + 40 - left, height = Math.max(...ys) + H + 40 - top
  const parts: string[] = []
  for (const n of nodes) if (n.line) parts.push(`<path d="${n.line}" stroke="${n.color}" fill="none" stroke-width="2" opacity="0.56"/>`)
  for (const n of nodes) {
    const x = n.x - left, y = n.y - top
    const main = n.id === ROOT
    const fill = main ? n.color : '#ffffff'
    const ink = main ? '#ffffff' : n.color
    const weight = n.bold ? ' font-weight="800"' : ''
    parts.push(`<rect x="${x}" y="${y}" width="${W}" height="${H}" rx="14" fill="${fill}" stroke="${n.color}"/>`)
    const chars = Array.from(n.label || '未命名主题')
    const lines = [chars.slice(0, 9).join(''), chars.slice(9, 18).join('')]
    if (chars.length > 18) lines[1] = lines[1].slice(0, 8) + '…'
    const visible = lines.filter(Boolean)
    const startY = y + H / 2 - (visible.length - 1) * 10 + 5
    visible.forEach((line, i) => parts.push(`<text x="${x + W / 2}" y="${startY + i * 20}" text-anchor="middle" font-size="${main ? 17 : 15}" fill="${ink}"${weight} font-family="Microsoft YaHei, PingFang SC, sans-serif">${esc(line)}</text>`))
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">${parts.join('')}</svg>`
}
