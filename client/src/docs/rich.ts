import type * as Y from 'yjs'
import StarterKit from '@tiptap/starter-kit'
import Collaboration from '@tiptap/extension-collaboration'
import { TextStyleKit } from '@tiptap/extension-text-style'
import TextAlign from '@tiptap/extension-text-align'
import Highlight from '@tiptap/extension-highlight'
import { TableKit } from '@tiptap/extension-table'

// Shared by the live editor and the headless editor used for export/version preview.
export function richExtensions(doc: Y.Doc) {
  return [
    StarterKit.configure({ undoRedo: false, link: false, heading: { levels: [1, 2, 3] } }),
    Collaboration.configure({ document: doc }),
    TextStyleKit.configure({ backgroundColor: false }),
    TextAlign.configure({ types: ['heading', 'paragraph'], defaultAlignment: 'left' }),
    Highlight, TableKit.configure({ table: { resizable: true, cellMinWidth: 56 } }),
  ]
}