// Run with Node 24: node --test src/collab/sheet.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import { advance } from './sheet.ts'

const sheet = { id: 's', revision: 1, rows: [1, 2], columns: [3, 4], cells: { '1:3': 'a', '2:4': 'b' } }
const revision = { sheet_id: 's', revision: 2, ops: [
  { type: 'insert_row', after_id: 1, id: 5 },
  { type: 'delete_column', col_id: 3 },
  { type: 'set_cell', row_id: 5, col_id: 4, value: 'c' },
] }

test('stable ids survive insert/delete and duplicate revisions are rejected', () => {
  const next = advance(sheet, revision)
  assert.deepEqual(next.rows, [1, 5, 2])
  assert.deepEqual(next.cells, { '2:4': 'b', '5:4': 'c' })
  assert.equal(advance(next, revision), null)
})

test('gap and deleted target require recovery, never a partial update', () => {
  assert.equal(advance(sheet, { ...revision, revision: 3 }), null)
  const stale = { type: 'set_cell', row_id: 1, col_id: 3, value: 'stale' }
  assert.equal(advance(sheet, { ...revision, ops: [...revision.ops, stale] }), null)
  assert.deepEqual(sheet.cells, { '1:3': 'a', '2:4': 'b' })
})

test('a restore revision cannot be replayed and forces a snapshot fetch', () => {
  const restore = { sheet_id: 's', revision: 2, ops: [{ type: 'restore', to_revision: 1 }] }
  assert.equal(advance(sheet, restore), null)
  assert.deepEqual(sheet.cells, { '1:3': 'a', '2:4': 'b' })
})
