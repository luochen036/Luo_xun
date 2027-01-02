import { ref } from 'vue'

export type ThemeId = 'tide' | 'shore'

export const THEME_STORAGE_KEY = 'luoxun:theme'

export const themeMeta: Record<ThemeId, { label: string; hint: string; loader: string; color: string }> = {
  tide: { label: '海蓝白', hint: '简净 · 潮汐', loader: '正在整理海风与潮汐…', color: '#f1f6fa' },
  shore: { label: '守岸人', hint: '星海 · 回响', loader: '正在聆听黑海岸的回响…', color: '#050f1e' },
}

const isTheme = (value: unknown): value is ThemeId => value === 'tide' || value === 'shore'

function initialTheme(): ThemeId {
  if (typeof document === 'undefined') return 'shore'
  const presets = document.documentElement.dataset.theme
  if (isTheme(presets)) return presets
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY)
    if (isTheme(saved)) return saved
  } catch { /* storage unavailable */ }
  return 'shore'
}

export const theme = ref<ThemeId>(initialTheme())

export function setTheme(next: ThemeId) {
  if (!isTheme(next)) return
  theme.value = next
  document.documentElement.dataset.theme = next
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', themeMeta[next].color)
  try { localStorage.setItem(THEME_STORAGE_KEY, next) } catch { /* storage unavailable */ }
}

export function useTheme() {
  return { theme, setTheme, themeMeta }
}
