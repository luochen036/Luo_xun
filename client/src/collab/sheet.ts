export type Sheet = {
  id: string; title: string; revision: number
  rows: number[]; columns: number[]; cells: Record<string, string>
}
export type Operation =
  | { type: 'set_cell'; row_id: number; col_id: number; value: string }
  | { type: 'clear_cell'; row_id: number; col_id: number }
  | { type: 'insert_row' | 'insert_column'; after_id?: number; id?: number }
  | { type: 'delete_row'; row_id: number }
  | { type: 'delete_column'; col_id: number }
  // Server-created revision: clients cannot replay it and fall back to a full snapshot.
  | { type: 'restore'; to_revision: number }
export type Revision = {
  sheet_id: string; op_id: string; actor_id: number; revision: number; ops: Operation[]; committed_at: string
}

// Validate against a private copy: a broken batch must never advance even part of the UI.
export function advance(base: Sheet, rev: Revision): Sheet | null {
  if (rev.sheet_id !== base.id || rev.revision !== base.revision + 1) return null
  const rows = [...base.rows], columns = [...base.columns], cells = { ...base.cells }
  for (const op of rev.ops) {
    if (op.type === 'set_cell' || op.type === 'clear_cell') {
      if (!rows.includes(op.row_id) || !columns.includes(op.col_id)) return null
      const key = `${op.row_id}:${op.col_id}`
      if (op.type === 'clear_cell') delete cells[key]
      else cells[key] = op.value
      continue
    }
    const row = op.type.endsWith('_row'), axis = row ? rows : columns
    if (op.type === 'insert_row' || op.type === 'insert_column') {
      const at = op.after_id == null ? axis.length : axis.indexOf(op.after_id) + 1
      if (!at || !op.id || axis.includes(op.id)) return null
      axis.splice(at, 0, op.id)
    } else if (op.type === 'delete_row' || op.type === 'delete_column') {
      const id = op.type === 'delete_row' ? op.row_id : op.col_id
      if (!axis.includes(id)) return null
      axis.splice(axis.indexOf(id), 1)
      for (const key of Object.keys(cells)) if (key.split(':')[row ? 0 : 1] === String(id)) delete cells[key]
    } else return null
  }
  return { ...base, rows, columns, cells, revision: rev.revision }
}
