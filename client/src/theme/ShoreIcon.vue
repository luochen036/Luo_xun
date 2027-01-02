<script setup lang="ts">
defineProps<{ name:string }>()
const paths: Record<string,string> = {
  消息:'M19 12a8 7 0 0 1-10 6.8L4 21l1-4A8 7 0 0 1 14 6M6 12q2 3 4 0t4 0',
  文件:'M14 8H10L7 5H2v14h18v-7M3 16q4-4 8-1t9-1',
  协作:'M13 6 6 9l4 10 10-6M6 9l14 4M4 9l2-3 2 3-2 3zM8 19l2-3 2 3-2 3zM18 13l2-3 2 3-2 3z',
  信箱:'M13 6H2v13h19v-8M2 7l9 7 6-5M3 18l5-6m7 0 5 6',
  管理:'M13 4l-2-1-8 4v5q1 6 8 10 7-4 8-10M7 12l4 4 4-6',
}
</script>
<template>
  <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">
    <path :d="paths[name]" />
    <path d="M18 0l1.5 4.5L24 6l-4.5 1.5L18 12l-1.5-4.5L12 6l4.5-1.5Z" fill="var(--star,#efd298)" stroke="none"/>
  </svg>
</template>
