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
.notice-pop{--notice:#12624d;--notice-soft:#eaf3ec;position:fixed;z-index:2000;top:18px;right:18px;left:auto;bottom:auto;margin:0;overflow:visible;width:min(378px,calc(100vw - 28px));display:flex;align-items:flex-start;gap:12px;padding:14px 14px 13px;border:1px solid #cbdcd0;border-left:4px solid var(--notice);border-radius:13px;background:#fffefa;color:#18382f;box-shadow:0 16px 44px #0b2c2a35;font:14px/1.55 'Microsoft YaHei UI','PingFang SC',sans-serif}
.notice-pop.kind-announcement{--notice:#8a5a17;--notice-soft:#fbf2df}
.notice-pop.kind-message{--notice:#12624d;--notice-soft:#e8f3ea}
.notice-pop.kind-invite{--notice:#2f6f8f;--notice-soft:#e9f2f7}
.notice-pop.kind-success{--notice:#237559;--notice-soft:#e8f4ec}
.notice-pop.kind-error{--notice:#a34328;--notice-soft:#faece5}
.notice-pop.kind-info{--notice:#566774;--notice-soft:#eef2f4}
.notice-glyph{display:grid;place-items:center;flex:none;width:32px;height:32px;border-radius:9px;background:var(--notice-soft);color:var(--notice);font:700 15px/1 'Microsoft YaHei UI','PingFang SC',sans-serif}
.notice-body{flex:1;min-width:0}
.notice-meta{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:3px}
.notice-meta b{color:var(--notice);font-size:11px;font-weight:600;letter-spacing:.06em}
.notice-meta time{flex:none;color:#73877c;font:11px Consolas,monospace}
.notice-body>strong{display:block;font-size:15px;line-height:1.4;overflow-wrap:anywhere}
.notice-body>p{max-height:108px;margin:5px 0 0;color:#52695e;font-size:13px;line-height:1.65;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere}
.notice-links{display:flex;align-items:center;gap:6px;margin-top:9px}
.notice-links button{border:0;border-radius:6px;padding:4px 8px;background:transparent;color:var(--notice);font:inherit;font-size:12px;cursor:pointer}
.notice-links button:hover{background:var(--notice-soft)}
.notice-links .notice-close{margin-left:auto;background:var(--notice);color:#fff}
.notice-links .notice-close:hover{filter:brightness(.92);background:var(--notice)}
.mailbox{width:min(690px,94vw);max-height:86dvh;padding:0;border:1px solid #cbdcd0;border-radius:16px;background:#fcfbf6;color:#18382f;box-shadow:0 24px 70px #0b2c2a45;font:14px/1.55 'Microsoft YaHei UI','PingFang SC',sans-serif;overflow:hidden}
.mailbox::backdrop{background:#102f2966}
.mailbox>header{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:20px 22px 14px;border-bottom:1px solid #d4dfd8}
.mailbox header small{color:#12624d;font:11px Consolas,monospace;letter-spacing:.14em}
.mailbox h2{display:flex;align-items:baseline;gap:10px;margin:4px 0 0;font:700 24px/1.2 'Songti SC',SimSun,serif;letter-spacing:.06em}
.mailbox h2 em{font:500 12px 'Microsoft YaHei UI',sans-serif;font-style:normal;color:#12624d;background:#e8f3ea;border-radius:99px;padding:3px 8px}
.mailbox-head-actions{display:flex;align-items:center;gap:7px}
.mailbox button{cursor:pointer;border:1px solid #cbdcd0;border-radius:7px;padding:6px 10px;background:#fffefa;color:#18382f;font:inherit;font-size:13px}
.mailbox button:hover:not(:disabled){border-color:#12624d}
.mailbox button:disabled{opacity:.45;cursor:default}
.mailbox-list{list-style:none;margin:0;padding:8px 12px;max-height:60dvh;overflow:auto}
.mailbox-list li{display:flex;align-items:flex-start;gap:11px;padding:12px 10px;border-bottom:1px solid #e1e9e2}
.mailbox-list li:last-child{border-bottom:0}
.mailbox-list li.unread{background:#f1f7f1;border-radius:9px}
.mailbox-list .notice-glyph{--notice:#237559;--notice-soft:#e8f4ec;width:30px;height:30px;border-radius:8px;font-size:13px}
.mailbox-list .notice-glyph.kind-announcement{--notice:#8a5a17;--notice-soft:#fbf2df}
.mailbox-list .notice-glyph.kind-message{--notice:#12624d;--notice-soft:#e8f3ea}
.mailbox-list .notice-glyph.kind-invite{--notice:#2f6f8f;--notice-soft:#e9f2f7}
.mailbox-list .notice-glyph.kind-error{--notice:#a34328;--notice-soft:#faece5}
.mailbox-list .notice-glyph.kind-info{--notice:#566774;--notice-soft:#eef2f4}
.mail-copy{flex:1;min-width:0}
.mail-head{display:flex;align-items:baseline;justify-content:space-between;gap:12px}
.mail-head strong{font-size:14px;font-weight:600;overflow-wrap:anywhere}
.mail-head time{flex:none;color:#73877c;font:11px Consolas,monospace}
.mail-copy p{margin:3px 0 0;color:#52695e;font-size:13px;line-height:1.65;white-space:pre-wrap;overflow-wrap:anywhere}
.mail-copy small{display:block;margin-top:4px;color:#73877c;font-size:11px}
.mail-copy small i{color:#12624d;font-style:normal;font-weight:600}
.mail-read{flex:none;margin-top:2px;font-size:12px!important}
.mailbox-empty{margin:0;padding:54px 24px;text-align:center;color:#73877c}
.mailbox>footer{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 22px;border-top:1px solid #d4dfd8;background:#f4f7f1}
.mailbox>footer span{color:#73877c;font-size:11px;line-height:1.5}
.mailbox>footer button{flex:none}
@media(max-width:720px){
  .notice-pop{top:12px;right:12px;width:calc(100vw - 24px);padding:12px}
  .notice-body>p{max-height:84px}
  .mailbox{width:96vw;max-height:90dvh}
  .mailbox>header{padding:16px 15px 12px}
  .mailbox-list{padding:5px 7px;max-height:62dvh}
  .mailbox-list li{padding:11px 8px;gap:8px}
  .mailbox-list .mail-read{padding:5px 7px}
  .mailbox>footer{padding:10px 15px}
  .mailbox>footer span{display:none}
}
</style>
