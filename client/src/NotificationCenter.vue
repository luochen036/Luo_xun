<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { config, me, serverBase } from './api'
import { useNotifications, type NoticeKind } from './notifications'

const {
  items, activeNotice, unreadCount, mailboxOpen,
  pushNotice, dismissNotice, markAllRead, openMailbox, closeMailbox, syncNotifications,
} = useNotifications()
const dialog = ref<HTMLDialogElement>()
const ackKey = () => `lx-announcement-ack:${serverBase}:${me.value?.id ?? 'anon'}`
function readAck() { try { return localStorage.getItem(ackKey()) || '' } catch { return '' } }
const announcementId = computed(() => config.value.announcement && me.value
  ? `announcement:${serverBase}:${me.value.id}:${config.value.announcement}` : '')
watch([() => config.value.announcement, () => me.value?.id], () => {
  const text = config.value.announcement, user = me.value
  if (!text || !user || location.hash.startsWith('#/admin') || readAck() === text) return
  pushNotice({ id: `announcement:${serverBase}:${user.id}:${text}`, kind: 'announcement', title: '系统公告', text })
}, { immediate: true })
watch(() => items.value.find(notice => notice.id === announcementId.value)?.read, read => {
  if (read && me.value && config.value.announcement) {
    try { localStorage.setItem(ackKey(), config.value.announcement) } catch { /* storage unavailable */ }
  }
}, { immediate: true })

const labels: Record<NoticeKind, string> = {
  announcement: '系统公告', message: '新消息', invite: '新邀请', success: '操作成功', error: '操作失败', info: '通知',
}
const glyphs: Record<NoticeKind, string> = {
  announcement: '公', message: '信', invite: '邀', success: '✓', error: '!', info: 'i',
}
const clock = new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })
const clockFull = new Intl.DateTimeFormat('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
const fullTime = (time: number) => clockFull.format(new Date(time))

watch(() => `${serverBase}|${me.value?.id ?? ''}`, () => {
  syncNotifications()
  if (mailboxOpen.value) closeMailbox()
}, { immediate: true })

watch(mailboxOpen, async open => {
  await nextTick()
  if (!dialog.value) return
  if (open && !dialog.value.open) dialog.value.showModal()
  if (!open && dialog.value.open) dialog.value.close()
})
</script>

<template>
  <Teleport to="body">
    <aside v-if="activeNotice" class="notice-pop" :class="`kind-${activeNotice.kind}`" role="alert" aria-live="assertive">
        <span class="notice-glyph" aria-hidden="true">{{ glyphs[activeNotice.kind] }}</span>
        <div class="notice-body">
          <div class="notice-meta"><b>{{ labels[activeNotice.kind] }}</b><time>{{ clock.format(new Date(activeNotice.time)) }}</time></div>
          <strong>{{ activeNotice.title }}</strong>
          <p v-if="activeNotice.text">{{ activeNotice.text }}</p>
          <div class="notice-links">
            <button type="button" @click="openMailbox">查看信箱</button>
            <button type="button" class="notice-close" @click="dismissNotice(activeNotice.id)">关闭</button>
          </div>
        </div>
    </aside>

    <dialog ref="dialog" class="mailbox" aria-labelledby="mailbox-title" @close="closeMailbox">
      <header>
        <div>
          <small>MAILBOX / LUOXUN</small>
          <h2 id="mailbox-title">信箱 <em v-if="unreadCount">{{ unreadCount }} 条未读</em></h2>
        </div>
        <div class="mailbox-head-actions">
          <button type="button" :disabled="!unreadCount" @click="markAllRead">全部已读</button>
          <button type="button" aria-label="关闭信箱" @click="closeMailbox">关闭 ×</button>
        </div>
      </header>
      <p v-if="!items.length" class="mailbox-empty">还没有消息记录。系统公告、新消息、邀请和操作结果会保存在这里。</p>
      <ol v-else class="mailbox-list">
        <li v-for="notice in items" :key="notice.id" :class="{ unread: !notice.read }">
          <span class="notice-glyph" :class="`kind-${notice.kind}`" aria-hidden="true">{{ glyphs[notice.kind] }}</span>
          <div class="mail-copy">
            <div class="mail-head"><strong>{{ notice.title }}</strong><time :datetime="new Date(notice.time).toISOString()" :title="fullTime(notice.time)">{{ clock.format(new Date(notice.time)) }}</time></div>
            <p v-if="notice.text">{{ notice.text }}</p>
            <small>{{ labels[notice.kind] }}<i v-if="!notice.read"> · 未读</i></small>
          </div>
          <button v-if="!notice.read" type="button" class="mail-read" @click="dismissNotice(notice.id)">标为已读</button>
        </li>
      </ol>
      <footer><span>记录按当前服务器和账号保存在本机，最多保留 200 条。</span><button type="button" @click="closeMailbox">关闭</button></footer>
    </dialog>
  </Teleport>
</template>

<style scoped>
.notice-pop { --notice: var(--accent); --notice-soft: var(--accent-soft); position: fixed; z-index: 2000; top: 18px; right: 18px; bottom: auto; left: auto; display: flex; align-items: flex-start; gap: 12px; width: min(390px, calc(100vw - 28px)); margin: 0; padding: 15px 15px 14px; overflow: visible; border: 1px solid var(--line); border-left: 4px solid var(--notice); border-radius: 15px; background: var(--paper); color: var(--ink); box-shadow: var(--shadow-lg); font: 14px/1.55 var(--font-body); }
.notice-pop.kind-announcement, .mailbox-list .notice-glyph.kind-announcement { --notice: var(--warn); --notice-soft: var(--warn-soft); }
.notice-pop.kind-message, .mailbox-list .notice-glyph.kind-message { --notice: var(--accent); --notice-soft: var(--accent-soft); }
.notice-pop.kind-invite, .mailbox-list .notice-glyph.kind-invite { --notice: var(--info); --notice-soft: var(--info-soft); }
.notice-pop.kind-success, .mailbox-list .notice-glyph.kind-success { --notice: var(--success); --notice-soft: var(--success-soft); }
.notice-pop.kind-error, .mailbox-list .notice-glyph.kind-error { --notice: var(--danger); --notice-soft: var(--danger-soft); }
.notice-pop.kind-info, .mailbox-list .notice-glyph.kind-info { --notice: var(--muted); --notice-soft: var(--paper-tint); }
.notice-glyph { display: grid; place-items: center; flex: none; width: 33px; height: 33px; border-radius: 10px; background: var(--notice-soft); color: var(--notice); font: 600 15px/1 var(--font-display); }
.notice-body { flex: 1; min-width: 0; }
.notice-meta { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 3px; }
.notice-meta b { color: var(--notice); font-size: 11px; font-weight: 600; letter-spacing: .06em; }
.notice-meta time { flex: none; color: var(--faint); font: 11px var(--font-mono); }
.notice-body > strong { display: block; color: var(--ink-strong); font-size: 15px; line-height: 1.4; overflow-wrap: anywhere; }
.notice-body > p { max-height: 108px; margin: 5px 0 0; overflow: auto; color: var(--muted); font-size: 13px; line-height: 1.65; white-space: pre-wrap; overflow-wrap: anywhere; }
.notice-links { display: flex; align-items: center; gap: 6px; margin-top: 9px; }
.notice-links button { padding: 5px 9px; border: 0; border-radius: 7px; background: transparent; color: var(--notice); font: inherit; font-size: 12px; cursor: pointer; }
.notice-links button:hover { background: var(--notice-soft); }
.notice-links .notice-close { margin-left: auto; background: var(--notice); color: var(--accent-contrast); }
.notice-links .notice-close:hover { background: var(--notice); filter: brightness(.96); }
.mailbox { width: min(700px, 94vw); max-height: 86dvh; padding: 0; overflow: hidden; border: 1px solid var(--line); border-radius: 20px; background: var(--paper); color: var(--ink); box-shadow: var(--shadow-lg); font: 14px/1.55 var(--font-body); }
.mailbox::backdrop { background: rgba(3, 16, 30, .56); backdrop-filter: blur(4px); }
.mailbox > header { display: flex; align-items: center; justify-content: space-between; gap: 14px; padding: 22px 24px 16px; border-bottom: 1px solid var(--line); }
.mailbox header small { color: var(--accent); font: 11px var(--font-mono); letter-spacing: .14em; }
.mailbox h2 { display: flex; align-items: baseline; gap: 10px; margin: 5px 0 0; color: var(--ink-strong); font: 600 26px/1.25 var(--font-display); letter-spacing: .06em; }
.mailbox h2 em { padding: 3px 9px; border-radius: 999px; background: var(--accent-soft); color: var(--accent); font: 500 11px var(--font-body); font-style: normal; }
.mailbox-head-actions { display: flex; align-items: center; gap: 7px; }
.mailbox button { padding: 7px 11px; border: 1px solid var(--line); border-radius: 9px; background: var(--input-bg); color: var(--ink); font: inherit; font-size: 12.5px; cursor: pointer; }
.mailbox button:hover:not(:disabled) { border-color: var(--line-strong); }
.mailbox button:disabled { opacity: .45; cursor: default; }
.mailbox-list { max-height: 60dvh; margin: 0; padding: 8px 12px; overflow: auto; list-style: none; }
.mailbox-list li { display: flex; align-items: flex-start; gap: 11px; margin: 3px 0; padding: 12px 10px; border-bottom: 1px solid var(--line-soft); }
.mailbox-list li:last-child { border-bottom: 0; }
.mailbox-list li.unread { border: 1px solid var(--line-soft); border-radius: 12px; background: var(--accent-softer); }
.mailbox-list .notice-glyph { width: 32px; height: 32px; border-radius: 9px; font-size: 13px; }
.mail-copy { flex: 1; min-width: 0; }
.mail-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
.mail-head strong { color: var(--ink-strong); font-size: 14px; font-weight: 600; overflow-wrap: anywhere; }
.mail-head time { flex: none; color: var(--faint); font: 11px var(--font-mono); }
.mail-copy p { margin: 3px 0 0; color: var(--muted); font-size: 13px; line-height: 1.65; white-space: pre-wrap; overflow-wrap: anywhere; }
.mail-copy small { display: block; margin-top: 4px; color: var(--faint); font-size: 11px; }
.mail-copy small i { color: var(--accent); font-style: normal; font-weight: 600; }
.mail-read { flex: none; margin-top: 2px; font-size: 12px !important; }
.mailbox-empty { margin: 0; padding: 54px 24px; color: var(--muted); text-align: center; }
.mailbox > footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 13px 24px; border-top: 1px solid var(--line); background: var(--paper-tint); }
.mailbox > footer span { color: var(--faint); font-size: 11px; line-height: 1.5; }
.mailbox > footer button { flex: none; }
@media (max-width: 720px) {
  .notice-pop { top: 12px; right: 12px; width: calc(100vw - 24px); padding: 12px; }
  .notice-body > p { max-height: 84px; }
  .mailbox { width: 96vw; max-height: 90dvh; }
  .mailbox > header { padding: 17px 15px 13px; }
  .mailbox-list { max-height: 62dvh; padding: 6px 7px; }
  .mailbox-list li { gap: 8px; padding: 11px 8px; }
  .mailbox-list .mail-read { padding: 5px 7px; }
  .mailbox > footer { padding: 11px 15px; }
  .mailbox > footer span { display: none; }
}
</style>
