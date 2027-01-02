<script setup lang="ts">
import { theme, setTheme, themeMeta, type ThemeId } from './theme'

defineProps<{ compact?: boolean }>()

const options: { id: ThemeId; icon: string }[] = [
  { id: 'tide', icon: 'M3 12c2.4 0 2.4-2 4.8-2s2.4 2 4.8 2 2.4-2 4.8-2 2.4 2 4.8 2M3 16.5c2.4 0 2.4-2 4.8-2s2.4 2 4.8 2 2.4-2 4.8-2 2.4 2 4.8 2' },
  { id: 'shore', icon: 'M12 12c-2.7-5.2-7-6.5-8.1-3.6-.9 2.4 2.4 4.5 8.1 3.6Zm0 0c2.7-5.2 7-6.5 8.1-3.6.9 2.4-2.4 4.5-8.1 3.6Zm0 0c-2.6 1-4.6 3.5-3.2 5.1 1.1 1.3 3.2-.7 3.2-5.1Zm0 0c2.6 1 4.6 3.5 3.2 5.1-1.1 1.3-3.2-.7-3.2-5.1ZM12 7v9' },
]
</script>

<template>
  <div class="theme-switch" :class="{ compact }" role="group" aria-label="界面主题">
    <button
      v-for="option in options"
      :key="option.id"
      type="button"
      :class="`theme-option ${option.id}`"
      :aria-pressed="theme === option.id"
      :title="`${themeMeta[option.id].label}主题 · ${themeMeta[option.id].hint}`"
      @click="setTheme(option.id)"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="option.icon" /></svg>
      <span class="theme-option-copy">
        <b>{{ themeMeta[option.id].label }}</b>
        <small>{{ themeMeta[option.id].hint }}</small>
      </span>
    </button>
  </div>
</template>

<style scoped>
.theme-switch {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px;
  width: min(310px, 100%);
  padding: 4px;
  border: 1px solid var(--line);
  border-radius: 15px;
  background: var(--paper-tint);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, .22);
}
.theme-option {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  padding: 7px 9px;
  border: 1px solid transparent;
  border-radius: 11px;
  background: transparent;
  color: var(--muted);
  text-align: left;
  line-height: 1.2;
}
.theme-option:hover:not([aria-pressed='true']) {
  border-color: var(--line);
  background: var(--paper);
  color: var(--ink);
}
.theme-option[aria-pressed='true'] {
  background: var(--paper);
  color: var(--ink-strong);
  border-color: var(--line-strong);
  box-shadow: var(--shadow-sm);
}
.theme-option svg {
  flex: none;
  width: 22px;
  height: 22px;
  padding: 3px;
  border-radius: 7px;
  background: var(--accent-soft);
  color: var(--accent);
  fill: none;
  stroke: currentColor;
  stroke-width: 1.55;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.theme-option.shore svg {
  color: var(--gold);
  background: var(--gold-soft);
}
.theme-option[aria-pressed='true'] svg {
  background: var(--accent);
  color: var(--accent-contrast);
}
.theme-option.shore[aria-pressed='true'] svg {
  background: var(--gold);
  color: #16253b;
}
.theme-option-copy {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.theme-option b {
  overflow: hidden;
  font-size: 12.5px;
  font-weight: 700;
  letter-spacing: .04em;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.theme-option small {
  overflow: hidden;
  color: var(--muted);
  font-size: 10px;
  letter-spacing: .05em;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.theme-switch.compact {
  width: 100%;
  padding: 3px;
  border-radius: 11px;
}
.theme-switch.compact .theme-option {
  justify-content: center;
  gap: 5px;
  padding: 6px 4px;
  border-radius: 8px;
}
.theme-switch.compact .theme-option svg {
  width: 18px;
  height: 18px;
  padding: 2px;
  border-radius: 6px;
}
.theme-switch.compact .theme-option b {
  font-size: 11px;
  letter-spacing: .02em;
}
.theme-switch.compact .theme-option small {
  display: none;
}
@media (max-width: 520px) {
  .theme-option {
    gap: 6px;
    padding: 6px 7px;
  }
  .theme-option small {
    display: none;
  }
}
</style>
