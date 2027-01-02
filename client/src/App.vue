<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { api, config, connectionLost, desktop, loadConfig, login, logout, me, online, onEvent, restore, serverBase, type PresenceStatus } from './api'
import Chat from './Chat.vue'
import Files from './Files.vue'
import Collab from './Collab.vue'
import { useNotifications } from './notifications'
import { theme, themeMeta } from './theme/theme'
import ThemeSwitch from './theme/ThemeSwitch.vue'
import ThemeLoader from './theme/ThemeLoader.vue'
import ShoreCharm from './theme/ShoreCharm.vue'
import ShoreIcon from './theme/ShoreIcon.vue'
import ShoreHero from './theme/ShoreHero.vue'

const tabs = [
  ['消息', 'M3 5h18v12H9l-5 4V5M8 10h8M8 13h5', '单聊、群聊与在线状态'],
  ['文件', 'M3 6h7l2 2h9v12H3zM12 10v7m-3-3 3 3 3-3', '校验、续传与传输记录'],
  ['协作', 'M3 4h18v16H3zM3 9h18M3 14h18M10 9v11', '表格、文档与共享资源'],
]
const tab = ref(0), busy = ref(true), ready = ref(false), register = ref(false), issue = ref('')
const name = ref(''), password = ref(''), origin = ref(serverBase)
const { pushNotice: notify, unreadCount, openMailbox } = useNotifications()
watch(() => config.value.registration_enabled, enabled => { if (!enabled) register.value = false })
watch(theme, next => { document.title = `${config.value.site_name || '洛讯'} · ${next === 'shore' ? '守岸人主题' : '工作台'}` }, { immediate: true })
watch(() => config.value.site_name, site => { document.title = `${site || '洛讯'} · ${theme.value === 'shore' ? '守岸人主题' : '工作台'}` }, { immediate: true })
function openAdmin() { window.location.hash = '#/admin' }
const presenceDialog = ref<HTMLDialogElement>(), presenceMode = ref<PresenceStatus>('online')
const customText = ref(''), presenceBusy = ref(false), presenceIssue = ref('')
const labels: Record<PresenceStatus, string> = { online: '在线', offline: '离线', custom: '自定义' }
const selfState = computed(() => {
  if (!online.value) return 'disconnected'
  if (me.value?.status === 'offline') return 'offline'
  return me.value?.status === 'custom' ? 'custom' : 'online'
})
const selfStatus = computed(() => me.value?.status === 'custom' ? (me.value.text || '自定义') : labels[me.value?.status || 'online'])
const isShore = computed(() => theme.value === 'shore')
const signinKicker = computed(() => register.value ? 'CREATE ACCOUNT' : 'WELCOME BACK')
const tideLines = Array.from({ length: 8 }, (_, i) => `M-90 ${430 + i * 38} C 120 ${346 + i * 34}, 280 ${532 + i * 30}, 464 ${446 + i * 36} S 700 ${366 + i * 38}, 860 ${452 + i * 36}`)
function openPresence() {
  presenceMode.value = me.value?.status || 'online'
  customText.value = me.value?.text || ''
  presenceIssue.value = ''
  nextTick(() => presenceDialog.value?.showModal())
}
async function savePresence() {
  if (presenceBusy.value) return
  const text = presenceMode.value === 'custom' ? customText.value.trim() : ''
  if (presenceMode.value === 'custom' && !text) {
    presenceIssue.value = '请输入自定义状态'
    return
  }
  presenceBusy.value = true
  presenceIssue.value = ''
  try {
    const result = await api<{status:PresenceStatus;text:string}>('presence/status', 'POST', {status: presenceMode.value, text})
    if (me.value) me.value = {...me.value, status: result.status, text: result.text}
    presenceDialog.value?.close()
    notify({ kind: 'success', title: '状态已更新', text: result.status === 'custom' ? `当前状态：${result.text}` : `当前状态：${labels[result.status]}` })
  } catch (e:any) { presenceIssue.value = e.message }
  finally { presenceBusy.value = false }
}
onEvent((type, data) => {
  if (type === 'presence.changed' && me.value && data.user_id === me.value.id) {
    me.value = {...me.value, status: data.status, text: data.text}
  }
})
onMounted(async()=>{
  void loadConfig()
  try { await restore() } catch(e:any){ if(e.status!==401) issue.value='无法恢复会话，请检查服务地址后登录' }
  finally { busy.value = false; ready.value = true }
})
async function submit(){
  if (busy.value) return
  busy.value = true; issue.value = ''
  try {
    if (me.value) await logout()
    else { await loadConfig(); await login(origin.value,name.value.trim(),password.value,register.value) }
    password.value=''; register.value=false; tab.value=0
  } catch(e:any){issue.value=e instanceof TypeError?'连接失败，请检查服务地址、网络和证书':e.message}
  finally{busy.value=false}
}
</script>

<template>
  <div v-if="!me" class="gate">
    <Transition name="boot">
      <div v-if="!ready" class="boot-screen" role="status" aria-live="polite">
        <div class="boot-brand">
          <span class="brand-seal" aria-hidden="true">洛</span>
          <div><strong>{{ config.site_name || '洛讯' }}</strong><small translate="no">LUOXUN / WORKSPACE</small></div>
        </div>
        <ThemeLoader :label="themeMeta[theme].loader" />
      </div>
    </Transition>

    <aside class="cover" :class="{ 'shore-cover': isShore }">
      <div class="cover-art" aria-hidden="true">
        <ShoreHero v-if="isShore" />
        <svg v-else class="tide-scene" viewBox="0 0 760 760" fill="none">
          <defs>
            <radialGradient id="tideDawn" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(584 368) rotate(90) scale(250)">
              <stop stop-color="#a7dcf5" stop-opacity=".42" /><stop offset="1" stop-color="#a7dcf5" stop-opacity="0" />
            </radialGradient>
            <linearGradient id="tideHalo" x1="300" y1="130" x2="680" y2="640" gradientUnits="userSpaceOnUse">
              <stop stop-color="#eaf8ff" stop-opacity=".8" /><stop offset=".55" stop-color="#b8e4fa" stop-opacity=".18" /><stop offset="1" stop-color="#b8e4fa" stop-opacity=".5" />
            </linearGradient>
          </defs>
          <circle cx="584" cy="368" r="250" fill="url(#tideDawn)" />
          <g class="tide-rings">
            <circle cx="584" cy="368" r="206" stroke="url(#tideHalo)" stroke-width="1.2" />
            <circle cx="584" cy="368" r="152" stroke="#d9f2ff" stroke-opacity=".25" stroke-width="1" stroke-dasharray="2 9" />
            <circle cx="584" cy="368" r="92" stroke="#e7f7ff" stroke-opacity=".34" stroke-width="1" />
            <path d="M330 368h34M804 368h34M584 114v34M584 588v34" stroke="#d9f2ff" stroke-opacity=".4" />
          </g>
          <circle cx="584" cy="368" r="18" fill="#eaf8ff" fill-opacity=".92" />
          <circle cx="584" cy="368" r="32" stroke="#eaf8ff" stroke-opacity=".36" />
          <g class="tide-lines">
            <path v-for="(d, i) in tideLines" :key="i" :d="d" stroke="#c7ebff" :stroke-opacity="0.12 + i * 0.055" stroke-width="1.25" />
          </g>
          <circle cx="250" cy="266" r="5" fill="#eaf8ff" fill-opacity=".75" />
          <circle cx="152" cy="478" r="3.5" fill="#f0d29a" fill-opacity=".8" />
          <path d="M84 612c42-18 62-18 104 0s62 18 104 0 62-18 104 0" stroke="#e7f7ff" stroke-opacity=".32" stroke-width="1.2" stroke-linecap="round" />
        </svg>
      </div>

      <header class="cover-top">
        <div class="brand">
          <span class="brand-seal" aria-hidden="true">洛</span>
          <span class="brand-copy">
            <strong>{{ config.site_name }}</strong>
            <small translate="no">LUOXUN / 局域网协作工作台</small>
          </span>
        </div>
        <span class="theme-badge"><i aria-hidden="true"></i>{{ isShore ? '守岸人 · 星海回响' : '海蓝白 · 简净' }}</span>
      </header>

      <div class="cover-stage">
        <div class="cover-copy">
          <p class="eyebrow">{{ isShore ? 'BLACK SHORES / 守岸人' : 'LUOXUN / CONNECT · CREATE · COLLABORATE' }}</p>
          <h2 v-if="isShore">潮声渐近，<span>我在岸边。</span></h2>
          <h2 v-else>让每一次沟通，<span>都有回响。</span></h2>
          <p class="cover-lead">{{ isShore ? '欢迎回来，漂泊者。' : '为局域网里的每一次讨论、传输与协作，留一张干净、可靠的工作台。' }}</p>
        </div>
      </div>

      <ul class="cover-features" aria-label="核心能力">
        <li><span>01</span><div><b>即时消息</b><small>单聊 · 群聊 · 附件与在线状态</small></div></li>
        <li><span>02</span><div><b>可靠传输</b><small>SHA-256 校验 · 断点续传</small></div></li>
        <li><span>03</span><div><b>共同书写</b><small>表格 · 文档 · 思维导图</small></div></li>
      </ul>

      <blockquote class="quote cover-quote" aria-label="相信奇迹的人，本身和奇迹一样了不起！-----洛尘">
        <p>相信奇迹的人，本身和奇迹一样了不起！<cite>-----洛尘</cite></p>
      </blockquote>
      <footer class="cover-foot"><span translate="no">LOCAL NETWORK / PRIVATE WORKSPACE</span><span>LUOXUN · 0.1</span></footer>
    </aside>

    <main class="signin-panel">
      <div class="signin-top">
        <span class="signin-state"><i aria-hidden="true"></i>{{ isShore ? '黑海岸的灯火已点亮' : '安全连接 · 局域网工作台' }}</span>
        <ThemeSwitch />
      </div>
      <form class="signin" @submit.prevent="submit">
        <p class="eyebrow">{{ signinKicker }}</p>
        <h1>{{ register ? '注册' + config.site_name : '登录' + config.site_name }}</h1>
        <p class="signin-lead">{{ register ? '创建账号后，即可与同伴开始协作。' : '输入你的账号，回到实验台。' }}</p>
        <label v-if="desktop">服务地址
          <input type="url" name="server" v-model.trim="origin" autocomplete="url" required placeholder="https://服务器地址" />
        </label>
        <label>用户名
          <input name="username" autocomplete="username" spellcheck="false" v-model="name" maxlength="32" required placeholder="输入用户名" />
        </label>
        <label>密码
          <input type="password" name="password" v-model="password" minlength="8" maxlength="128" :autocomplete="register?'new-password':'current-password'" required placeholder="至少 8 个字符" />
        </label>
        <p v-if="issue" class="form-error" role="alert">{{ issue }}</p>
        <button class="enter" :disabled="busy">
          <span>{{ busy ? (ready ? '请稍候…' : '正在连接…') : register ? '注册并登录' : '登录' }}</span>
          <ThemeLoader v-if="busy" compact aria-hidden="true" />
          <svg v-else viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14m-5-5 5 5-5 5"/></svg>
        </button>
        <button v-if="config.registration_enabled" type="button" class="switch" @click="register=!register;issue=''">{{ register ? '已有账号？返回登录' : '没有账号？创建一个' }}</button>
        <p v-else class="closed">管理员暂未开放新用户注册</p>
        <p class="signin-note">{{ isShore ? '星光会记得每一次安静的抵达。请使用已授权的账号登录。' : '仅限已授权的课程与局域网环境使用。' }}</p>
      </form>
      <footer class="signin-foot"><span>{{ config.site_name }} · 局域网实验小组工作台</span><span>稳定连接 · 本地优先</span></footer>
    </main>
  </div>

  <div v-else class="workspace">
    <nav class="rail" :class="{ 'shore-rail': isShore }" aria-label="工作台">
      <div class="rail-brand">
        <span class="brand-seal" aria-hidden="true">洛</span>
        <span class="rail-brand-copy">
          <strong :title="config.site_name">{{ config.site_name }}</strong>
          <small translate="no">LUOXUN / WORKSPACE</small>
        </span>
      </div>

      <p class="rail-label">工作台</p>
      <div class="rail-nav">
        <button v-for="([title,d,hint],i) in tabs" :key="title" class="rail-tab" :aria-label="title" :aria-current="tab===i?'page':undefined" :title="hint" @click="tab=i">
          <span class="rail-icon"><ShoreIcon v-if="isShore" :name="title"/><svg v-else width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" aria-hidden="true"><path :d="d"/></svg></span>
          <span class="rail-copy"><b>{{ title }}</b><small>{{ hint }}</small></span>
        </button>
      </div>

      <p class="rail-label">更多</p>
      <div class="rail-tools">
        <button class="mail-entry" type="button" :aria-label="`打开信箱，${unreadCount} 条未读`" @click="openMailbox">
          <span class="rail-icon mail-icon" aria-hidden="true"><ShoreIcon v-if="isShore" name="信箱"/><template v-else>✉</template><b v-if="unreadCount">{{ unreadCount > 99 ? '99+' : unreadCount }}</b></span>
          <span class="rail-copy"><b>信箱</b><small>公告与消息记录</small></span>
        </button>
        <button v-if="me.role==='admin'" type="button" aria-label="管理员控制台" title="管理员控制台" @click="openAdmin">
          <span v-if="isShore" class="rail-icon"><ShoreIcon name="管理"/></span>
          <svg v-else width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" aria-hidden="true"><path d="M4 20v-9l4-3 4 3 4-3 4 3v9M3 20h18M8 20v-5h8v5"/></svg>
          <span class="rail-copy"><b>管理</b><small>运营控制台</small></span>
        </button>
      </div>

      <div v-if="!isShore" class="rail-spacer"></div>
      <ShoreCharm v-if="isShore" />
      <blockquote class="quote rail-quote" aria-label="相信奇迹的人，本身和奇迹一样了不起！-----洛尘">
        <p>相信奇迹的人，本身和奇迹一样了不起！<cite>-----洛尘</cite></p>
      </blockquote>
      <ThemeSwitch compact class="rail-theme" />

      <button class="identity" :title="`${me.username} · ${selfStatus}，点击设置状态`" :aria-label="`我的状态：${selfStatus}`" @click="openPresence">
        <span class="identity-avatar" aria-hidden="true">{{ Array.from(me.username)[0] }}</span>
        <i :class="[selfState, {live: selfState==='online'}]" aria-hidden="true"></i>
        <span class="identity-copy"><b>{{ me.username }}</b><small>{{ selfStatus }}</small></span>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="m9 6 6 6-6 6"/></svg>
      </button>
      <button class="logout" :disabled="busy" title="退出登录" @click="submit">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M10 5H5v14h5M14 8l4 4-4 4m4-4H9"/></svg><span>退出</span>
      </button>
    </nav>

    <div class="panels">
      <p v-if="connectionLost || issue" class="reconnecting" role="status">{{ issue || '实时连接中断，正在重连…' }} <button v-if="issue" @click="issue=''">关闭</button></p>
      <Chat v-show="tab===0"/><Files v-show="tab===1"/><Collab v-show="tab===2"/>
    </div>

    <dialog ref="presenceDialog" class="status-dialog" aria-labelledby="status-title">
      <form @submit.prevent="savePresence">
        <p class="eyebrow">PRESENCE</p>
        <h3 id="status-title">我的状态</h3>
        <p class="presence-hint">好友会实时看到你的状态。断开连接后自动显示离线。</p>
        <label v-for="mode in (['online','offline','custom'] as PresenceStatus[])" :key="mode">
          <input type="radio" name="presence" :value="mode" v-model="presenceMode">
          <b>{{ labels[mode] }}</b><span>{{ mode==='online' ? '可以及时回复' : mode==='offline' ? '暂时不被打扰' : '告诉好友你正在做什么' }}</span>
        </label>
        <input v-if="presenceMode==='custom'" v-model.trim="customText" maxlength="30" required aria-label="自定义状态内容" placeholder="例如：实验中，稍后回复">
        <p v-if="presenceIssue" class="presence-error" role="alert">{{ presenceIssue }}</p>
        <footer><button type="button" :disabled="presenceBusy" @click="presenceDialog?.close()">取消</button><button class="primary" :disabled="presenceBusy">{{ presenceBusy ? '保存中…' : '保存状态' }}</button></footer>
      </form>
    </dialog>
  </div>
</template>

<style scoped>
.gate { position: relative; display: grid; grid-template-columns: minmax(0, 1.08fr) minmax(470px, .92fr); min-height: 100dvh; background: var(--bg); color: var(--ink); }
.boot-screen { position: fixed; inset: 0; z-index: 80; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 28px; background-color: var(--bg); background-image: var(--bg-pattern), var(--bg-image); background-size: var(--bg-size), auto, auto, auto; background-repeat: repeat, no-repeat, no-repeat; }
.boot-brand { display: flex; align-items: center; gap: 12px; }
.boot-brand .brand-seal { width: 42px; height: 42px; border-radius: 13px; font-size: 21px; }
.boot-brand div { display: flex; flex-direction: column; gap: 2px; }
.boot-brand strong { color: var(--ink-strong); font: 700 20px/1.2 var(--font-display); letter-spacing: .1em; }
.boot-brand small { color: var(--muted); font: 9.5px/1.4 var(--font-mono); letter-spacing: .16em; }
.boot-enter-active, .boot-leave-active { transition: opacity .3s ease, visibility .3s ease; }
.boot-enter-from, .boot-leave-to { opacity: 0; visibility: hidden; }

.brand { display: flex; align-items: center; gap: 12px; min-width: 0; }
.brand-seal { display: grid; place-items: center; flex: none; width: 42px; height: 42px; border-radius: 13px; background: var(--accent); color: var(--accent-contrast); font: 700 21px/1 var(--font-display); letter-spacing: 0; box-shadow: 0 8px 22px var(--accent-glow); }
.brand-copy { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.cover .brand-copy strong { color: var(--cover-ink); font: 700 22px/1.15 var(--font-display); letter-spacing: .1em; }
.brand-copy small { color: var(--cover-muted); font: 9.5px/1.4 var(--font-mono); letter-spacing: .15em; white-space: nowrap; }

.cover { position: relative; isolation: isolate; display: flex; flex-direction: column; gap: clamp(18px, 3vh, 30px); min-width: 0; min-height: 100dvh; padding: clamp(28px, 4vw, 56px) clamp(30px, 5vw, 76px) clamp(22px, 3.4vh, 36px); overflow: hidden; background: var(--cover-bg); color: var(--cover-ink); }
.cover::after { content: ''; position: absolute; inset: 0; z-index: 1; background: var(--cover-veil); pointer-events: none; }
.cover > :not(.cover-art) { position: relative; z-index: 2; }
.cover-art { position: absolute; inset: 0; z-index: 0; pointer-events: none; }
.cover .brand-seal { background: rgba(244, 251, 255, .95); color: #0a4c80; box-shadow: 0 8px 26px rgba(0, 18, 42, .2); }
.shore-cover .brand-seal { background: linear-gradient(140deg, #ecd3a2, #b98f4d); color: #081a2e; box-shadow: 0 8px 28px rgba(224, 194, 138, .24); }
.tide-scene { position: absolute; right: -20%; bottom: -12%; width: min(68vw, 800px); height: auto; opacity: .9; }
.cover-top { display: flex; align-items: center; justify-content: space-between; gap: 18px; flex-wrap: wrap; }
.theme-badge { display: inline-flex; align-items: center; gap: 8px; padding: 7px 12px; border: 1px solid var(--cover-line); border-radius: 999px; background: var(--cover-chip); color: var(--cover-ink); font-size: 11px; letter-spacing: .09em; white-space: nowrap; backdrop-filter: blur(8px); }
.theme-badge i { width: 6px; height: 6px; border-radius: 50%; background: #cfeaff; box-shadow: 0 0 10px rgba(190, 229, 255, .8); }
.shore-cover .theme-badge i { background: #e3ca96; box-shadow: 0 0 10px rgba(227, 202, 150, .75); }
.cover-stage { flex: 1; display: flex; align-items: center; padding: clamp(8px, 4vh, 34px) 0; }
.cover-copy { width: min(500px, 94%); }
.cover-copy .eyebrow { margin-bottom: 18px; color: var(--cover-muted); letter-spacing: .18em; }
.cover-copy h2 { margin: 0; color: var(--cover-ink); font: 600 clamp(36px, 3.72vw, 56px)/1.26 var(--font-display); letter-spacing: .035em; text-wrap: balance; }
.cover-copy h2 span { display: block; }
.shore-cover .cover-copy h2 span { color: #d9ebff; text-shadow: 0 0 36px rgba(119, 192, 255, .24); }
.shore-cover .cover-art { opacity: 1; }
.shore-cover::after { background: linear-gradient(90deg,#041428b0 12%,#04142880 40%,transparent 62%),linear-gradient(0deg,#030e20 0%,transparent 41%); }
.shore-cover .cover-copy { width: 53%; }
.shore-cover .cover-copy h2 { font-size: clamp(22px, 3.5vw, 54px); white-space: nowrap; }
@media (max-width: 720px) {
  .shore-cover .cover-copy h2 { font-size: clamp(22px, 6.7vw, 32px); }
  .shore-cover .cover-copy .eyebrow { letter-spacing: .05em; }
  .shore-cover .cover-quote { text-shadow: 0 1px 5px #020b18; }
}
.cover-lead { max-width: 420px; margin: 22px 0 0; color: var(--cover-muted); font-size: 14px; line-height: 1.9; letter-spacing: .02em; }
.cover-features { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); margin: 0; padding: 18px 0 0; border-top: 1px solid var(--cover-line); list-style: none; }
.cover-features li { display: flex; gap: 10px; align-items: flex-start; min-width: 0; padding-right: 14px; }
.cover-features li + li { padding-left: 16px; border-left: 1px solid var(--cover-line); }
.cover-features span { flex: none; padding-top: 2px; color: var(--cover-muted); font: 10px/1.6 var(--font-mono); letter-spacing: .08em; }
.cover-features b { display: block; color: var(--cover-ink); font-size: 12.5px; font-weight: 600; letter-spacing: .05em; }
.cover-features small { display: block; margin-top: 3px; color: var(--cover-muted); font-size: 10.5px; line-height: 1.55; }
.quote { position: relative; margin: 0; }
.quote p { margin: 0; font-family: var(--font-display); }
.cover-quote { max-width: 580px; padding-left: 17px; border-left: 2px solid rgba(229, 208, 166, .72); }
.cover-quote p { color: #f5eddb; font-size: 16px; line-height: 1.8; letter-spacing: .055em; }
.cover-quote cite { display: block; margin-top: 3px; color: var(--cover-muted); font: 11px/1.5 var(--font-mono); font-style: normal; letter-spacing: .1em; }
.cover-foot { display: flex; justify-content: space-between; gap: 16px; color: var(--cover-muted); font: 9.5px/1.5 var(--font-mono); letter-spacing: .12em; opacity: .78; }

.signin-panel { position: relative; display: flex; flex-direction: column; justify-content: space-between; gap: 22px; min-width: 0; min-height: 100dvh; padding: clamp(24px, 3.2vw, 48px) clamp(26px, 5vw, 88px) clamp(20px, 3vw, 32px); overflow: auto; background-color: var(--bg); background-image: radial-gradient(62% 46% at 100% 0%, var(--accent-soft), transparent 74%), var(--bg-pattern); background-size: auto, var(--bg-size); }
.signin-top { display: flex; align-items: center; justify-content: space-between; gap: 14px; flex-wrap: wrap; width: 100%; max-width: 520px; margin: 0 auto; }
.signin-state { display: inline-flex; align-items: center; gap: 8px; color: var(--muted); font-size: 12px; letter-spacing: .04em; white-space: nowrap; }
.signin-state i { width: 6px; height: 6px; border-radius: 50%; background: var(--success); box-shadow: 0 0 0 4px var(--success-soft); }
html[data-theme="shore"] .signin-state i { background: var(--gold); box-shadow: 0 0 0 4px var(--gold-soft); }
.signin { display: flex; flex-direction: column; width: 100%; max-width: 400px; margin: auto; padding: 16px 0 0; }
.signin > .eyebrow { margin-bottom: 10px; color: var(--accent); }
.signin h1 { margin: 0; color: var(--ink-strong); font: 600 clamp(32px, 3vw, 42px)/1.25 var(--font-display); letter-spacing: .06em; text-wrap: balance; }
.signin-lead { margin: 10px 0 26px; color: var(--muted); font-size: 13.5px; line-height: 1.75; }
.signin label { display: block; margin: 0 0 16px; color: var(--ink); font-size: 12.5px; font-weight: 600; letter-spacing: .05em; }
.signin input { display: block; width: 100%; margin-top: 7px; padding: 13px 14px; font-size: 15px; font-weight: 400; letter-spacing: .01em; background-color: var(--input-bg); border: 1px solid var(--line); border-radius: 12px; box-shadow: inset 0 1px 2px rgba(6, 25, 43, .03); transition: border-color .18s ease, box-shadow .18s ease, background-color .18s ease; }
.signin input:hover { border-color: var(--line-strong); }
.signin input:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 4px var(--accent-glow); }
.form-error { margin: -2px 0 12px; padding: 9px 11px; border: 1px solid color-mix(in srgb, var(--danger) 28%, transparent); border-radius: 10px; background: var(--danger-soft); color: var(--danger); font-size: 12.5px; line-height: 1.6; }
.enter { display: flex; align-items: center; justify-content: center; gap: 10px; width: 100%; margin-top: 4px; padding: 13px 18px; border: 1px solid transparent; border-radius: 12px; background: var(--accent); color: var(--accent-contrast); font-size: 15px; font-weight: 700; letter-spacing: .07em; box-shadow: 0 10px 24px var(--accent-glow); transition: transform .18s ease, background-color .18s ease, box-shadow .18s ease, border-color .18s ease; }
.enter:hover:not(:disabled) { border-color: transparent; background: var(--accent-strong); transform: translateY(-1px); box-shadow: 0 14px 30px var(--accent-glow); }
.enter:active:not(:disabled) { transform: translateY(0); }
.enter:disabled { opacity: .78; cursor: default; }
.enter svg { flex: none; width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; transition: transform .18s ease; }
.enter:hover:not(:disabled) svg { transform: translateX(3px); }
.switch { width: 100%; margin-top: 10px; padding: 10px; border: 0; border-radius: 10px; background: transparent; color: var(--accent); font-size: 13px; font-weight: 500; }
.switch:hover:not(:disabled) { border-color: transparent; background: var(--accent-softer); }
.closed { margin: 10px 0 0; padding: 10px; border-radius: 10px; background: var(--paper-tint); color: var(--muted); font-size: 12.5px; text-align: center; }
.signin-note { margin: 22px 0 0; padding-top: 18px; border-top: 1px solid var(--line-soft); color: var(--faint); font-size: 11.5px; line-height: 1.7; }
.signin-foot { display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; width: 100%; max-width: 460px; margin: 0 auto; padding-top: 20px; color: var(--faint); font: 10px/1.6 var(--font-mono); letter-spacing: .06em; }

.workspace { display: flex; height: 100dvh; overflow: hidden; background: var(--bg); color: var(--ink); }
.rail { position: relative; z-index: 5; display: flex; flex-direction: column; align-items: stretch; gap: 3px; flex: none; width: 236px; padding: 18px 14px 12px; overflow-x: hidden; overflow-y: auto; background: var(--rail-bg); color: var(--rail-ink); box-shadow: var(--rail-shadow); }
.rail::before { content: ''; position: absolute; top: -80px; right: -90px; width: 210px; height: 210px; border: 1px solid var(--rail-line); border-radius: 50%; box-shadow: 0 0 0 28px transparent, 0 0 0 29px var(--rail-line), 0 0 0 60px transparent, 0 0 0 61px var(--rail-line); opacity: .6; pointer-events: none; }
.rail-brand { position: relative; display: flex; align-items: center; gap: 11px; padding: 2px 6px 10px; margin-bottom: 2px; min-width: 0; }
.rail .brand-seal { width: 40px; height: 40px; border-radius: 12px; background: rgba(246, 252, 255, .95); color: #0a4c80; font-size: 20px; box-shadow: 0 8px 18px rgba(0, 26, 56, .2); }
html[data-theme="shore"] .rail .brand-seal { background: linear-gradient(140deg, #e8cd9b, #b78f50); color: #07182b; box-shadow: 0 8px 22px rgba(221, 192, 134, .2); }
.rail-brand-copy { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.rail strong { max-width: 100%; overflow: hidden; color: var(--rail-ink); font: 700 21px/1.25 var(--font-display); letter-spacing: .11em; text-overflow: ellipsis; white-space: nowrap; }
.rail-brand-copy small { color: var(--rail-faint); font: 9px/1.4 var(--font-mono); letter-spacing: .13em; white-space: nowrap; }
.rail-label { position: relative; margin: 7px 9px 2px; color: var(--rail-faint); font-size: 9.5px; letter-spacing: .2em; }
.rail-nav, .rail-tools { display: flex; flex-direction: column; gap: 4px; }
.rail-tab, .rail-tools button { display: flex; align-items: center; gap: 11px; width: 100%; padding: 7px 10px; border: 1px solid transparent; border-radius: 13px; background: transparent; color: var(--rail-muted); text-align: left; transition: background-color .18s ease, border-color .18s ease, color .18s ease, transform .18s ease; }
.rail-tab:hover, .rail-tools button:hover { border-color: transparent; background: var(--rail-hover); color: var(--rail-ink); }
.rail-icon { display: grid; place-items: center; flex: none; width: 32px; height: 32px; border-radius: 10px; background: rgba(255, 255, 255, .065); color: currentColor; transition: background-color .18s ease, color .18s ease; }
.rail-copy { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.rail-copy b { color: inherit; font-size: 14px; font-weight: 600; letter-spacing: .04em; }
.rail-copy small { overflow: hidden; color: inherit; opacity: .66; font-size: 10px; line-height: 1.45; letter-spacing: .01em; text-overflow: ellipsis; white-space: nowrap; }
.rail-tab:hover .rail-icon, .rail-tools button:hover .rail-icon { background: rgba(255, 255, 255, .12); }
.rail-tab[aria-current="page"] { background: var(--rail-active-bg); color: var(--rail-active-ink); border-color: transparent; box-shadow: 0 12px 28px rgba(0, 18, 40, .22); }
.rail-tab[aria-current="page"] .rail-icon { background: var(--accent); color: var(--accent-contrast); }
.rail-tab[aria-current="page"] .rail-copy small { color: var(--rail-active-muted); opacity: 1; }
html[data-theme="shore"] .rail-tab[aria-current="page"] { border-color: rgba(148, 207, 255, .2); box-shadow: inset 0 1px 0 rgba(224, 244, 255, .12), 0 14px 30px rgba(0, 8, 24, .22); }
html[data-theme="shore"] .rail-tab[aria-current="page"] .rail-icon { box-shadow: 0 0 18px rgba(122, 199, 255, .28); }
.rail-tools .mail-entry { position: relative; }
.mail-icon { position: relative; font-size: 17px; line-height: 1; }
.mail-icon b { position: absolute; top: -8px; right: -9px; min-width: 17px; padding: 1px 4px; border-radius: 999px; background: #e3f2ff; color: #0b4c80; font: 700 10px/1.4 var(--font-mono); text-align: center; box-shadow: 0 0 0 2px #0d4574; }
html[data-theme="shore"] .mail-icon b { background: #ddc38c; color: #0a2138; box-shadow: 0 0 0 2px #071a31; }
.rail-spacer { flex: 1 1 14px; min-height: 8px; }
.rail-quote { margin: 2px 1px 8px; padding: 12px 12px 11px; border: 1px solid var(--rail-line); border-radius: 13px; background: rgba(255, 255, 255, .055); color: var(--rail-ink); }
.rail-quote p { color: var(--rail-ink); font-size: 12.5px; line-height: 1.8; letter-spacing: .04em; }
.rail-quote cite { display: block; margin-top: 4px; color: var(--rail-muted); font: 10px/1.4 var(--font-mono); font-style: normal; letter-spacing: .07em; }
html[data-theme="shore"] .rail-quote cite { color: var(--gold); }
.rail-theme { width: 100%; margin: 0 0 8px; --paper-tint: rgba(255, 255, 255, .05); --paper: rgba(255, 255, 255, .1); --line: var(--rail-line); --line-strong: rgba(255, 255, 255, .22); --ink: var(--rail-ink); --ink-strong: var(--rail-ink); --muted: var(--rail-muted); --accent-soft: rgba(255, 255, 255, .08); --gold-soft: rgba(216, 190, 134, .11); --shadow-sm: none; }
.identity { position: relative; display: flex; align-items: center; gap: 9px; width: 100%; margin-top: 2px; padding: 9px 8px; border: 1px solid var(--rail-line); border-radius: 13px; background: rgba(255, 255, 255, .055); color: var(--rail-ink); text-align: left; }
.identity:hover { border-color: var(--rail-line); background: var(--rail-hover); }
.identity-avatar { display: grid; place-items: center; flex: none; width: 34px; height: 34px; border-radius: 11px; background: rgba(255, 255, 255, .12); color: var(--rail-ink); font: 600 16px/1 var(--font-display); }
.identity > i { position: absolute; left: 34px; top: 31px; display: block; flex: none; width: 8px; height: 8px; border-radius: 50%; background: var(--presence-unknown); box-shadow: 0 0 0 2px #0b406c; }
html[data-theme="shore"] .identity > i { box-shadow: 0 0 0 2px #071a31; }
.identity > i.live { background: var(--presence-online); }
.identity > i.custom { background: var(--presence-custom); }
.identity > i.offline { background: var(--presence-offline); }
.identity-copy { display: flex; flex: 1; flex-direction: column; gap: 1px; min-width: 0; }
.identity-copy b { overflow: hidden; color: var(--rail-ink); font-size: 12.5px; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }
.identity-copy small { overflow: hidden; color: var(--rail-muted); font-size: 10.5px; line-height: 1.45; text-overflow: ellipsis; white-space: nowrap; }
.identity > svg { flex: none; width: 15px; height: 15px; color: var(--rail-faint); }
.logout { display: flex; align-items: center; justify-content: center; gap: 6px; width: 100%; margin-top: 2px; padding: 8px; border: 1px solid transparent; border-radius: 10px; background: transparent; color: var(--rail-muted); font-size: 12px; letter-spacing: .04em; }
.logout:hover:not(:disabled) { border-color: transparent; background: var(--rail-hover); color: var(--rail-ink); }
.logout svg { flex: none; width: 16px; height: 16px; }

.panels { position: relative; flex: 1; min-width: 0; min-height: 0; overflow: hidden; background-color: var(--bg); background-image: var(--bg-pattern), var(--bg-image); background-size: var(--bg-size), auto, auto, auto; background-repeat: repeat, no-repeat, no-repeat; }
.panels > :not(.reconnecting) { position: relative; z-index: 1; }
.reconnecting { position: absolute; z-index: 20; top: 0; left: 50%; width: max-content; max-width: 94%; margin: 0; padding: 7px 16px; border: 1px solid var(--warn-line); border-top: 0; border-radius: 0 0 12px 12px; background: var(--warn-soft); color: var(--warn); font-size: 12.5px; transform: translateX(-50%); box-shadow: var(--shadow-md); }
.reconnecting button { margin-left: 8px; padding: 3px 8px; border: 0; border-radius: 6px; background: transparent; color: inherit; font-size: 12px; text-decoration: underline; }

.status-dialog { width: min(410px, 92vw); padding: 26px; border: 1px solid var(--line); border-radius: 20px; background: var(--paper); color: var(--ink); box-shadow: var(--shadow-lg); }
.status-dialog::backdrop { background: rgba(3, 16, 30, .56); backdrop-filter: blur(5px); }
.status-dialog form > .eyebrow { margin-bottom: 6px; color: var(--accent); }
.status-dialog h3 { margin: 0 0 6px; color: var(--ink-strong); font: 600 24px/1.3 var(--font-display); letter-spacing: .05em; }
.presence-hint { margin: 0 0 16px; color: var(--muted); font-size: 13px; line-height: 1.65; }
.status-dialog form > label { display: flex; align-items: center; gap: 9px; margin: 8px 0; padding: 11px 12px; border: 1px solid var(--line); border-radius: 11px; background: var(--input-bg-soft); cursor: pointer; }
.status-dialog form > label:hover { border-color: var(--line-strong); }
.status-dialog form > label:has(input:checked) { border-color: var(--accent); background: var(--accent-soft); }
.status-dialog form > label b { color: var(--ink); font-size: 13.5px; font-weight: 600; }
.status-dialog form > label span { margin-left: auto; color: var(--muted); font-size: 12px; }
.status-dialog input[type="text"], .status-dialog input:not([type]) { width: 100%; margin: 8px 0 4px; padding: 11px 12px; }
.presence-error { margin: 8px 0 0; color: var(--danger); font-size: 12.5px; }
.status-dialog footer { display: flex; justify-content: flex-end; gap: 8px; margin-top: 18px; }
.status-dialog footer button { padding: 9px 16px; border: 1px solid var(--line); border-radius: 10px; background: var(--input-bg); color: var(--ink); font-size: 13px; }
.status-dialog .primary { border-color: transparent; background: var(--accent); color: var(--accent-contrast); font-weight: 600; }
.status-dialog .primary:hover:not(:disabled) { border-color: transparent; background: var(--accent-strong); }

.shore-rail .rail-icon { color:#a8dfff; background:radial-gradient(circle,#489de72e,transparent 74%); }
.shore-rail .rail-tab[aria-current] .rail-icon { --star:#275893; }
.shore-rail .rail-tab[aria-current]::after { content:''; width:24px; height:22px; margin-left:auto; background:url('./theme/shore-wing.svg') center/contain no-repeat; }
@media (min-width:1121px) {
  .shore-rail { width:clamp(236px,20vw,282px); padding-block:12px 8px; }
  .shore-rail .rail-label, .shore-rail .rail-copy small { display:none; }
  .shore-rail .rail-tab, .shore-rail .rail-tools button { padding-block:4px; }
  .shore-rail .rail-quote { padding:6px 10px; margin-bottom:3px; text-align:center; background:none; border:0; }
  .shore-rail .rail-quote p { font-size:12px; line-height:1.5; }
  .shore-rail .rail-theme { margin-bottom:2px; }
}
@media (min-width:1121px) and (max-height:760px) {
  .shore-rail .rail-quote { display:none; }
  .shore-rail .rail-brand { padding-bottom:3px; }
}
@media (max-width: 1120px) {
  .shore-rail .rail-tab[aria-current]::after { display:none; }
  .shore-rail .identity { margin-top:auto; }
  .rail { align-items: center; width: 92px; padding: 16px 10px 12px; gap: 4px; }
  .rail-brand { padding: 0 0 14px; }
  .rail-brand-copy, .rail-label, .rail-tab .rail-copy, .rail-tools .rail-copy, .rail-quote, .rail-theme, .identity-copy, .identity > svg { display: none; }
  .rail-nav, .rail-tools { align-items: center; width: 100%; }
  .rail-tab, .rail-tools button { justify-content: center; padding: 10px 8px; }
  .identity { justify-content: center; padding: 9px 8px; }
  .identity > i { left: 50%; top: auto; bottom: 7px; margin-left: 7px; }
  .rail-spacer { min-height: 6px; }
}
@media (max-width: 1040px) {
  .gate { grid-template-columns: 1fr; }
  .cover { min-height: auto; gap: 16px; padding: 22px clamp(22px, 5vw, 44px) 20px; }
  .cover-art { opacity: .52; }
  .tide-scene { right: -180px; bottom: -180px; width: 600px; }
  .cover-stage { align-items: flex-start; padding: 8px 0 2px; }
  .cover-copy { width: 100%; max-width: 640px; }
  .cover-copy .eyebrow { margin-bottom: 10px; }
  .cover-copy h2 { font-size: clamp(28px, 4.6vw, 42px); }
  .cover-lead { max-width: 560px; margin-top: 12px; font-size: 13px; line-height: 1.75; }
  .cover-features, .cover-foot { display: none; }
  .cover-quote { max-width: 640px; padding-top: 2px; }
  .cover-quote p { font-size: 13.5px; }
  .cover-quote cite { display: inline; margin-left: 5px; }
  .signin-panel { justify-content: flex-start; gap: 20px; min-height: auto; padding: 22px clamp(22px, 6vw, 60px) 28px; }
  .signin { margin: 0 auto; padding-top: 4px; }
  .signin-top { max-width: 500px; }
  .signin-foot { padding-top: 0; }
}
@media (max-width: 720px) {
  .gate { display: flex; flex-direction: column; }
  .cover { gap: 12px; padding: 18px 20px 16px; }
  .cover-art { opacity: .34; }
  .tide-scene { right: -220px; bottom: -210px; width: 520px; }
  .brand-seal { width: 38px; height: 38px; border-radius: 12px; font-size: 19px; }
  .cover .brand-copy strong { font-size: 19px; }
  .brand-copy small { font-size: 8.5px; letter-spacing: .1em; }
  .theme-badge { display: none; }
  .cover-stage { padding: 8px 0 0; }
  .cover-copy .eyebrow { margin-bottom: 8px; font-size: 9.5px; letter-spacing: .13em; }
  .cover-copy h2 { font-size: clamp(25px, 7.2vw, 32px); line-height: 1.3; }
  .cover-lead { display: none; }
  .cover-quote { margin-top: 2px; padding-left: 12px; }
  .cover-quote p { font-size: 12px; line-height: 1.65; letter-spacing: .02em; }
  .cover-quote cite { display: block; margin-left: 0; font-size: 9.5px; }
  .signin-panel { gap: 16px; padding: 20px 20px calc(20px + env(safe-area-inset-bottom)); }
  .signin-top { justify-content: center; max-width: none; }
  .signin-state { display: none; }
  .signin-top .theme-switch { width: min(330px, 100%); }
  .signin { padding-top: 0; }
  .signin h1 { font-size: 30px; }
  .signin-lead { margin-bottom: 20px; }
  .signin-foot { display: none; }

  .workspace { flex-direction: column-reverse; }
  .rail { flex-direction: row; align-items: center; gap: 2px; width: 100%; padding: 6px 8px calc(6px + env(safe-area-inset-bottom)); overflow: visible; box-shadow: 0 -8px 28px rgba(6, 30, 52, .16); }
  .rail::before, .rail-brand, .rail-label, .rail-spacer, .rail-quote, .rail-theme, .rail > .shore-charm { display: none; }
  .rail-nav, .rail-tools { flex-direction: row; gap: 2px; width: auto; min-width: 0; }
  .rail-nav { flex: 3 1 0; }
  .rail-tools { flex: 2 1 0; }
  .rail-tab, .rail-tools button { flex: 1 1 0; flex-direction: column; justify-content: center; gap: 3px; min-width: 0; padding: 6px 2px; border-radius: 11px; }
  .rail-tab .rail-copy, .rail-tools .rail-copy { display: flex; align-items: center; }
  .rail-copy b { font-size: 11px; letter-spacing: .02em; }
  .rail-copy small { display: none; }
  .rail-icon { width: 25px; height: 25px; border-radius: 8px; background: transparent; }
  .rail-tab[aria-current="page"] .rail-icon { width: 29px; height: 24px; }
  .rail-tab[aria-current="page"] { box-shadow: none; }
  .rail-tab svg, .rail-tools button > svg { width: 19px; height: 19px; }
  .mail-icon { font-size: 17px; }
  .mail-icon b { top: -7px; right: -11px; box-shadow: 0 0 0 2px #0d4574; }
  .shore-rail .identity { margin-top:0; }
  .identity { flex: 0 0 auto; width: auto; margin: 0; padding: 6px; border-color: transparent; background: transparent; }
  .identity-avatar { width: 30px; height: 30px; border-radius: 10px; font-size: 14px; }
  .identity > i { left: 50%; top: auto; bottom: 4px; margin-left: 7px; }
  .logout { flex: 0 0 auto; flex-direction: column; gap: 3px; width: auto; margin: 0; padding: 6px 7px; border-radius: 10px; font-size: 11px; }
  .logout svg { width: 19px; height: 19px; }
  .logout span { line-height: 1.2; }
}
@media (max-width: 380px) {
  .cover { padding-inline: 16px; }
  .signin-panel { padding-inline: 16px; }
  .logout { padding-inline: 5px; }
  .identity { padding-inline: 4px; }
}
</style>
