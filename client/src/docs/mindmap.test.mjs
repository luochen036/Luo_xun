// Run with Node 24: node --test src/docs/mindmap.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import * as Y from 'yjs'
import { ROOT, resolveTree, sceneNodes, mindmapSVG } from './mindmap.ts'

function build(entries) {
  const doc = new Y.Doc()
  const map = doc.getMap('mindmap')
  doc.transact(() => { for (const [key, value] of entries) map.set(key, value) })
  return { doc, map }
}
const nodeA = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
const nodeB = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'

test('concurrent cycles resolve to the same visible tree without writes', () => {
  const { doc, map } = build([
    [`parent:${nodeA}`, nodeB], [`parent:${nodeB}`, nodeA],
    [`text:${nodeA}`, '甲'], [`text:${nodeB}`, '乙'],
  ])
  const before = [...map.entries()].sort()
  const tree = resolveTree(map)
  // The later id in sort order is reparented to root; no repair is written back.
  assert.equal(tree.parents.get(nodeB), ROOT)
  assert.deepEqual(tree.children.get(ROOT), [nodeB])
  assert.deepEqual(tree.children.get(nodeB), [nodeA])
  assert.deepEqual([...map.entries()].sort(), before)
  doc.destroy()
})

test('layout places children right or down and export SVG carries labels and colors', () => {
  const { doc, map } = build([
    [`parent:${nodeA}`, ROOT], [`text:${nodeA}`, '分支<&>'], [`color:${nodeA}`, '#296896'], [`bold:${nodeA}`, true],
  ])
  const right = sceneNodes(map, new Set())
  const child = right.nodes.find(n => n.id === nodeA)
  assert.ok(child.x > right.nodes[0].x)
  assert.equal(child.y, right.nodes[0].y)
  map.set('layout', 'down')
  const down = sceneNodes(map, new Set())
  const moved = down.nodes.find(n => n.id === nodeA)
  assert.ok(moved.y > down.nodes[0].y)
  const collapsed = sceneNodes(map, new Set([ROOT]))
  assert.equal(collapsed.nodes.length, 1)
  const svg = mindmapSVG(map)
  assert.match(svg, /^<svg xmlns=/)
  assert.match(svg, /分支&lt;&amp;&gt;/)
  assert.match(svg, /#296896/)
  assert.match(svg, /font-weight="800"/)
  doc.destroy()
})
