<script setup lang="ts">
import { computed, useId } from 'vue'
import { theme, themeMeta } from './theme'

const props = defineProps<{ label?: string; compact?: boolean }>()
const uid = useId().replace(/[^a-zA-Z0-9_-]/g, '')
const wingA = `${uid}-wing-a`
const wingB = `${uid}-wing-b`
const wingC = `${uid}-wing-c`
const text = computed(() => props.label ?? themeMeta[theme.value].loader)
</script>

<template>
  <div class="theme-loader" :class="{ compact }" role="status" aria-live="polite" :aria-label="text">
    <span v-if="theme === 'shore'" class="loader-shore" aria-hidden="true">
      <svg viewBox="0 0 110 110" fill="none">
        <defs>
          <linearGradient :id="wingA" x1="18" y1="18" x2="56" y2="67" gradientUnits="userSpaceOnUse">
            <stop stop-color="#d9f3ff" /><stop offset=".45" stop-color="#77c7ff" /><stop offset="1" stop-color="#2c6be0" />
          </linearGradient>
          <linearGradient :id="wingB" x1="92" y1="18" x2="54" y2="67" gradientUnits="userSpaceOnUse">
            <stop stop-color="#d9f3ff" /><stop offset=".45" stop-color="#77c7ff" /><stop offset="1" stop-color="#2c6be0" />
          </linearGradient>
          <linearGradient :id="wingC" x1="55" y1="48" x2="55" y2="88" gradientUnits="userSpaceOnUse">
            <stop stop-color="#8fd8ff" /><stop offset="1" stop-color="#3d72e0" stop-opacity=".55" />
          </linearGradient>
        </defs>
        <g class="loader-orbit">
          <ellipse cx="55" cy="55" rx="48" ry="19" transform="rotate(-24 55 55)" stroke="#8dd7ff" stroke-opacity=".45" stroke-width="1.1" stroke-dasharray="2 6" />
          <circle cx="95" cy="33" r="2.4" fill="#e5c88d" />
          <path d="m15 77 1.5 3.8 3.8 1.5-3.8 1.5L15 87.6l-1.5-3.8-3.8-1.5 3.8-1.5L15 77Z" fill="#dcefff" />
        </g>
        <g class="loader-wing wing-left">
          <path d="M53 55C42 30 18 20 16 39c-1.7 15 15 24 37 16Z" :fill="`url(#${wingA})`" stroke="#e7f7ff" stroke-opacity=".75" stroke-width=".8" />
          <path d="M53 57C42 58 30 73 41 80c10 5.5 14-6 12-23Z" :fill="`url(#${wingC})`" stroke="#c8ebff" stroke-opacity=".55" stroke-width=".7" />
          <path d="M49 54C38 42 27 35 21 38M48 60C41 65 38 72 42 76" stroke="#eefaff" stroke-opacity=".55" stroke-width=".7" stroke-linecap="round" />
        </g>
        <g class="loader-wing wing-right">
          <path d="M57 55c11-25 35-35 37-16 1.7 15-15 24-37 16Z" :fill="`url(#${wingB})`" stroke="#e7f7ff" stroke-opacity=".75" stroke-width=".8" />
          <path d="M57 57c11 1 23 16 12 23-10 5.5-14-6-12-23Z" :fill="`url(#${wingC})`" stroke="#c8ebff" stroke-opacity=".55" stroke-width=".7" />
          <path d="M61 54c11-12 22-19 28-16M62 60c7 5 10 12 6 16" stroke="#eefaff" stroke-opacity=".55" stroke-width=".7" stroke-linecap="round" />
        </g>
        <path d="M55 44c-2.2 8-2.2 25 0 36" stroke="#e8d39e" stroke-width="2.2" stroke-linecap="round" />
        <path d="M53.5 44c-2.5-6-6-10-9.5-11M56.5 44c2.5-6 6-10 9.5-11" stroke="#e8d39e" stroke-width="1" stroke-linecap="round" />
        <circle cx="55" cy="40" r="2.4" fill="#fff8e7" />
      </svg>
    </span>
    <span v-else class="loader-tide" aria-hidden="true"><i></i><i></i><i></i></span>
    <span v-if="!compact" class="loader-label">{{ text }}</span>
  </div>
</template>

<style scoped>
.theme-loader {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 14px;
  color: var(--ink);
}
.theme-loader.compact {
  display: inline-flex;
  flex-direction: row;
  gap: 0;
  width: 1.3em;
  height: 1.3em;
  vertical-align: -.28em;
}
.loader-shore svg {
  display: block;
  width: 92px;
  height: 92px;
  overflow: visible;
  filter: drop-shadow(0 0 12px rgba(112, 190, 255, .35));
}
.theme-loader.compact .loader-shore svg {
  width: 1.4em;
  height: 1.4em;
  filter: none;
}
.theme-loader.compact .loader-shore svg stop { stop-color: currentColor; }
.theme-loader.compact .loader-shore svg > path { stroke: currentColor; }
.theme-loader.compact .loader-shore svg > circle { fill: currentColor; }
.theme-loader.compact .loader-shore svg .loader-wing path:nth-child(3) { stroke: currentColor; opacity: .55; }
.theme-loader.compact .loader-shore svg .loader-orbit ellipse { stroke: currentColor; opacity: .45; }
.theme-loader.compact .loader-shore svg .loader-orbit path { fill: currentColor; }
.theme-loader.compact .loader-shore svg .loader-orbit circle { fill: currentColor; }
.loader-orbit {
  transform-origin: 55px 55px;
  animation: loader-orbit 7s linear infinite;
}
.loader-wing {
  transform-box: fill-box;
  transform-origin: 92% 58%;
  animation: loader-wing 1.35s ease-in-out infinite;
}
.wing-left { transform-origin: 8% 58%; animation-name: loader-wing-left; }
.loader-label {
  color: var(--muted);
  font-size: 13px;
  letter-spacing: .08em;
}
.loader-tide {
  display: flex;
  align-items: flex-end;
  gap: 6px;
  height: 34px;
  padding: 0 4px;
}
.loader-tide i {
  display: block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--accent);
  animation: loader-tide 1s ease-in-out infinite;
}
.loader-tide i:nth-child(2) { animation-delay: .14s; opacity: .78; }
.loader-tide i:nth-child(3) { animation-delay: .28s; opacity: .56; }
.theme-loader.compact .loader-tide {
  gap: 2px;
  height: 1em;
  padding: 0;
  transform: translateY(.05em);
}
.theme-loader.compact .loader-tide i {
  width: .26em;
  height: .26em;
  background: currentColor;
}
@keyframes loader-tide {
  0%, 100% { transform: translateY(0); }
  45% { transform: translateY(-13px); }
}
@keyframes loader-orbit {
  to { transform: rotate(360deg); }
}
@keyframes loader-wing {
  0%, 100% { transform: scaleX(1); }
  50% { transform: scaleX(.7); }
}
@keyframes loader-wing-left {
  0%, 100% { transform: scaleX(1); }
  50% { transform: scaleX(.7); }
}
@media (prefers-reduced-motion: reduce) {
  .loader-orbit, .loader-wing, .loader-tide i { animation: none; }
}
</style>
