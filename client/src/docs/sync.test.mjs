import test from 'node:test'
import assert from 'node:assert/strict'
import * as Y from 'yjs'

test('three concurrent clients retain every rich, Markdown and map edit after exchange', () => {
  const docs = [new Y.Doc(), new Y.Doc(), new Y.Doc()]
  const initial = Y.encodeStateAsUpdate(docs[0])
  docs.forEach(doc => Y.applyUpdate(doc, initial))
  const updates = []
  docs.forEach((doc, i) => {
    doc.once('update', data => updates.push(data))
    doc.transact(() => {
      const paragraph = new Y.XmlElement('paragraph')
      paragraph.insert(0, [new Y.XmlText('编辑者 ' + i + '：')])
      doc.getXmlFragment('default').insert(0, [paragraph])
      doc.getText('markdown').insert(0, `- 清单 ${i}\n`)
      doc.getMap('mindmap').set('text:node-' + i, '主题 ' + i)
    })
  })
  for (const update of updates) docs.forEach(doc => Y.applyUpdate(doc, update))
  const state = docs.map(doc => ({
    rich: doc.getXmlFragment('default').toString(),
    markdown: doc.getText('markdown').toString(),
    map: [...doc.getMap('mindmap').entries()].sort(),
  }))
  assert.equal(state[1].rich, state[0].rich)
  assert.equal(state[2].markdown, state[0].markdown)
  assert.deepEqual(state[2].map, state[0].map)
  for (let i = 0; i < 3; i++) {
    assert.match(state[0].rich, new RegExp('编辑者 ' + i))
    assert.match(state[0].markdown, new RegExp('清单 ' + i))
    assert.equal(state[0].map.find(([key]) => key === 'text:node-' + i)[1], '主题 ' + i)
  }
})
