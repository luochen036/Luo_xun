<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { api, config, connectionLost, desktop, loadConfig, login, logout, me, online, onEvent, restore, serverBase, type PresenceStatus } from './api'
import Chat from './Chat.vue'
import Files from './Files.vue'
import Collab from './Collab.vue'

const tabs = [
  ['消息','M3 5h18v12H9l-5 4V5M8 10h8M8 13h5'],
  ['文件','M3 6h7l2 2h9v12H3zM12 10v7m-3-3 3 3 3-3'],
  ['协作','M3 4h18v16H3zM3 9h18M3 14h18M10 9v11'],
]
const tab = ref(0), busy = ref(true), register = ref(false), issue = ref('')
const name = ref(''), password = ref(''), origin = ref(serverBase)
const noticeClosed = ref(false)
const ackKey = () => `lx-announcement-ack:${serverBase}:${me.value?.id ?? 'anon'}`
function readAck() { try { return localStorage.getItem(ackKey()) || '' } catch { return '' } }
function syncNotice() { noticeClosed.value = !config.value.announcement || readAck() === config.value.announcement }
watch([() => config.value.announcement, () => me.value?.id], syncNotice, { immediate: true })
function knowNotice() {
  try { localStorage.setItem(ackKey(), config.value.announcement) } catch { /* storage unavailable */ }
  noticeClosed.value = true
}
watch(() => config.value.registration_enabled, enabled => { if (!enabled) register.value = false })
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
  finally {busy.value=false}
})
async function submit(){
  busy.value=true; issue.value=''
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
    <aside class="cover">
      <strong>{{ config.site_name }} <small> / LUOXUN</small></strong>
      <svg viewBox="0 0 440 340" aria-hidden="true">
        <g v-for="n in 18" :key="n" fill="none" :stroke="n===8?'#d6f778':'#80bca7'" :stroke-width="n===8?4:1">
          <path :d="`M-20 ${80+n*13} C130 ${420-n*6} 250 ${-130+n*16} 480 ${65+n*12}`"/>
        </g>
        <circle cx="102" cy="231" r="9" fill="#d6f778"/><circle cx="324" cy="98" r="9" fill="#d6f778"/>
      </svg>
      <div><b>在同一张实验台旁。</b><p>发消息、传文件，一起记录实验数据。</p></div>
    </aside>
    <form class="signin" @submit.prevent="submit">
      <small>LUOXUN &nbsp; / &nbsp; {{register?'创建账号':'工作台'}}</small>
      <h1>{{ register ? '注册' + config.site_name : '登录' + config.site_name }}</h1>
      <label v-if="desktop">服务地址<input type="url" v-model.trim="origin" required /></label>
      <label>用户名<input autocomplete="username" v-model="name" maxlength="32" required placeholder="输入用户名" /></label>
      <label>密码<input type="password" v-model="password" minlength="8" maxlength="128" :autocomplete="register?'new-password':'current-password'" required placeholder="至少 8 个字符" /></label>
      <p v-if="issue" role="alert">{{issue}}</p>
      <button class="enter" :disabled="busy">{{busy?'请稍候…':register?'注册并登录':'登录'}} <span>→</span></button>
      <button v-if="config.registration_enabled" type="button" class="switch" @click="register=!register;issue=''">{{register?'已有账号？返回登录':'没有账号？创建一个'}}</button>
      <p v-else class="closed">管理员暂未开放新用户注册</p>
    </form>
  </div>
  <div v-else class="workspace">
    <nav class="rail" aria-label="工作台">
      <strong :title="config.site_name">{{ config.site_name }}</strong>
      <button v-for="([title,d],i) in tabs" :key="title" :aria-current="tab===i?'page':undefined" @click="tab=i">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path :d="d"/></svg>{{title}}
      </button>
      <button v-if="me.role==='admin'" title="管理员控制台" @click="openAdmin">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path d="M4 20v-9l4-3 4 3 4-3 4 3v9M3 20h18M8 20v-5h8v5"/></svg>管理
      </button>
      <button class="identity" :title="`${me.username} · ${selfStatus}，点击设置状态`" :aria-label="`我的状态：${selfStatus}`" @click="openPresence">
        <i :class="[selfState, {live: selfState==='online'}]"></i><span><b>{{ me.username }}</b><small>{{ selfStatus }}</small></span>
      </button>
      <button :disabled="busy" @click="submit">退出</button>
    </nav>
    <div class="panels">
      <p v-if="connectionLost || issue" class="reconnecting" role="status">{{issue||'实时连接中断，正在重连…'}} <button v-if="issue" @click="issue=''">关闭</button></p>
      <Chat v-show="tab===0"/><Files v-show="tab===1"/><Collab v-show="tab===2"/>
      <p v-if="config.announcement && !noticeClosed" class="announcement" role="status">公告 · {{ config.announcement }} <button @click="knowNotice">知道了</button></p>
    </div>
    <dialog ref="presenceDialog" class="status-dialog" aria-labelledby="status-title">
      <form @submit.prevent="savePresence">
        <h3 id="status-title">我的状态</h3>
        <p>好友会实时看到你的状态。断开连接后自动显示离线。</p>
        <label v-for="mode in (['online','offline','custom'] as PresenceStatus[])" :key="mode">
          <input type="radio" name="presence" :value="mode" v-model="presenceMode">
          <b>{{ labels[mode] }}</b><span>{{ mode==='online' ? '可以及时回复' : mode==='offline' ? '暂时不被打扰' : '告诉好友你正在做什么' }}</span>
        </label>
        <input v-if="presenceMode==='custom'" v-model.trim="customText" maxlength="30" required aria-label="自定义状态内容" placeholder="例如：实验中，稍后回复">
        <p v-if="presenceIssue" role="alert">{{ presenceIssue }}</p>
        <footer><button type="button" :disabled="presenceBusy" @click="presenceDialog?.close()">取消</button><button class="primary" :disabled="presenceBusy">{{ presenceBusy ? '保存中…' : '保存状态' }}</button></footer>
      </form>
    </dialog>
  </div>
</template>

<style>
:root { --ink:#18382f; --muted:#5b7168; --line:#d4dfd8; --accent:#12624d; --paper:#fcfbf6; color:var(--ink); background:var(--paper);font:15px/1.5 'Microsoft YaHei UI','PingFang SC',sans-serif }
* { box-sizing:border-box } body { margin:0 }
button,input,textarea,select { font:inherit;color:inherit;background:#fffefa;border:1px solid var(--line);border-radius:7px;padding:8px 12px;min-width:0 }
button { cursor:pointer } button:hover:not(:disabled) { border-color:var(--accent) } button:disabled { opacity:.55;cursor:default }
:focus-visible { outline:2px solid #389579;outline-offset:2px }
.gate { min-height:100dvh;display:grid;grid-template-columns:45% 1fr }
.cover,.rail { background:#103d34;color:#f4f7e7 }
.cover { display:flex;flex-direction:column;justify-content:space-between;padding:clamp(24px,5vw,80px);overflow:hidden }
.cover strong,.rail strong { font-size:21px;letter-spacing:.12em }.cover b { font-size:clamp(22px,2.4vw,38px);font-family:SimSun,serif }.cover p { color:#bdd5cb;margin-bottom:0 }
.cover svg { width:140%;margin-left:-20%;max-height:54vh }.gate small { font:600 12px Consolas,monospace;letter-spacing:.16em }
.signin { margin:auto;width:min(370px,85%);padding:34px 0 }.signin h1{font-size:32px;margin:10px 0 32px}.signin label{display:block;margin:17px 0;font-size:14px}.signin input{display:block;width:100%;margin-top:7px;padding:13px;font-size:16px}.signin p{color:#a94125}
.enter,.switch {width:100%;padding:13px;border:0}.enter{margin-top:12px;background:var(--accent);color:white}.enter span{float:right}.switch{background:none;color:var(--accent);margin-top:8px}
.workspace{display:flex;height:100dvh}.rail{display:flex;flex-direction:column;align-items:center;gap:10px;width:84px;padding:22px 8px 12px}.rail strong{margin-bottom:30px}.rail button{display:grid;justify-items:center;gap:4px;background:none;border:0;width:100%;font-size:13px;color:#d2e2dc;padding:12px 6px}.rail button:hover{background:#ffffff15}.rail button[aria-current]{background:#d6f778;color:#113d32}
.rail .identity{display:flex;align-items:center;gap:7px;margin-top:auto;padding:10px 2px;width:100%;border:0;background:none;color:#f4f7e7;text-align:left;font-size:12px;overflow:hidden}.rail .identity:hover{background:#ffffff12}.rail .identity>i{display:block;flex:none;width:8px;height:8px;border-radius:50%;background:#ffac75}.rail .identity>i.live{background:#d6f778}.rail .identity>i.custom{background:#8ac9ff}.rail .identity>i.offline{background:#ffac75}.identity span{display:flex;flex-direction:column;min-width:0;line-height:1.25}.identity b{font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.identity small{font-size:10px;color:#bdd5cb;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.status-dialog{width:min(390px,91vw);border:1px solid var(--line);border-radius:16px;padding:24px;background:var(--paper);color:var(--ink);box-shadow:0 18px 50px #0b2c2a35}.status-dialog::backdrop{background:#102f2966}.status-dialog h3{margin:0 0 6px;font-size:20px}.status-dialog p{font-size:13px;color:var(--muted);margin:0 0 16px}.status-dialog form>label{display:flex;align-items:center;gap:9px;padding:11px 10px;border:1px solid var(--line);border-radius:8px;margin:8px 0;cursor:pointer}.status-dialog form>label:has(input:checked){border-color:var(--accent);background:#edf6ee}.status-dialog form>label span{margin-left:auto;color:var(--muted);font-size:12px}.status-dialog input[type=text],.status-dialog input:not([type]){width:100%;margin:8px 0 4px}.status-dialog footer{display:flex;justify-content:flex-end;gap:8px;margin-top:18px}.status-dialog .primary{background:var(--accent);border-color:transparent;color:white}
.panels{position:relative;min-width:0;min-height:0;flex:1}.reconnecting{position:absolute;z-index:20;top:0;left:50%;transform:translateX(-50%);background:#ffe3b6;color:#633209;padding:6px 14px;margin:0;border-radius:0 0 10px 10px;width:max-content;max-width:94%}
.announcement{position:absolute;z-index:19;bottom:14px;left:50%;transform:translateX(-50%);background:#123f34;color:#f4f7e7;padding:6px 14px;margin:0;border-radius:10px;box-shadow:0 6px 22px #0b2c2a30;width:max-content;max-width:92%;overflow-wrap:anywhere}.announcement button{color:#d6f778;background:none;border:0;padding:2px 4px;margin-left:8px}
.rail strong{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.signin .closed{color:var(--muted);font-size:13px;margin-top:10px;text-align:center}
@media(max-width:720px){.gate{display:flex;flex-direction:column}.cover{padding:18px 8%}.cover svg,.cover div,.rail strong{display:none}.workspace{flex-direction:column-reverse}.rail{width:auto;flex-direction:row;padding:4px 8px calc(4px + env(safe-area-inset-bottom));gap:3px}.rail button{padding:6px 0;gap:0}.rail .identity{margin:auto;flex:0 0 20%;text-align:left;padding:6px 2px}.identity small{display:none}.rail svg{width:20px;height:20px}.status-dialog form>label span{display:none}}
</style>
