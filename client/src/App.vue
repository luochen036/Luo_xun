<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { desktop, login, logout, me, online, restore, serverBase } from './api'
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
onMounted(async()=>{
  try { await restore() } catch(e:any){ if(e.status!==401) issue.value='无法恢复会话，请检查服务地址后登录' }
  finally {busy.value=false}
})
async function submit(){
  busy.value=true; issue.value=''
  try {
    if (me.value) await logout()
    else await login(origin.value,name.value.trim(),password.value,register.value)
    password.value=''; register.value=false; tab.value=0
  } catch(e:any){issue.value=e instanceof TypeError?'连接失败，请检查服务地址、网络和证书':e.message}
  finally{busy.value=false}
}
</script>

<template>
  <div v-if="!me" class="gate">
    <aside class="cover">
      <strong>洛讯 <small> / LUOXUN</small></strong>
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
      <h1>{{register?'注册洛讯':'登录洛讯'}}</h1>
      <label v-if="desktop">服务地址<input type="url" v-model.trim="origin" required /></label>
      <label>用户名<input autocomplete="username" v-model="name" maxlength="32" required placeholder="输入用户名" /></label>
      <label>密码<input type="password" v-model="password" minlength="8" maxlength="128" :autocomplete="register?'new-password':'current-password'" required placeholder="至少 8 个字符" /></label>
      <p v-if="issue" role="alert">{{issue}}</p>
      <button class="enter" :disabled="busy">{{busy?'请稍候…':register?'注册并登录':'登录'}} <span>→</span></button>
      <button type="button" class="switch" @click="register=!register;issue=''">{{register?'已有账号？返回登录':'没有账号？创建一个'}}</button>
    </form>
  </div>
  <div v-else class="workspace">
    <nav class="rail" aria-label="工作台">
      <strong>洛讯</strong>
      <button v-for="([title,d],i) in tabs" :key="title" :aria-current="tab===i?'page':undefined" @click="tab=i">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path :d="d"/></svg>{{title}}
      </button>
      <div class="identity" :title="me.username"><i :class="{live:online}"></i>{{me.username}}</div>
      <button :disabled="busy" @click="submit">退出</button>
    </nav>
    <div class="panels">
      <p v-if="!online || issue" class="reconnecting" role="status">{{issue||'实时连接中断，正在重连…'}} <button v-if="issue" @click="issue=''">关闭</button></p>
      <Chat v-show="tab===0"/><Files v-show="tab===1"/><Collab v-show="tab===2"/>
    </div>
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
.identity{margin-top:auto;text-overflow:ellipsis;white-space:nowrap;overflow:hidden;max-width:100%;font-size:13px}.identity i{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:4px;background:#ffac75}.identity i.live{background:#d6f778}
.panels{position:relative;min-width:0;min-height:0;flex:1}.reconnecting{position:absolute;z-index:20;top:0;left:50%;transform:translateX(-50%);background:#ffe3b6;color:#633209;padding:6px 14px;margin:0;border-radius:0 0 10px 10px;width:max-content;max-width:94%}
@media(max-width:720px){.gate{display:flex;flex-direction:column}.cover{padding:18px 8%}.cover svg,.cover div,.rail strong{display:none}.workspace{flex-direction:column-reverse}.rail{width:auto;flex-direction:row;padding:4px 8px calc(4px + env(safe-area-inset-bottom));gap:3px}.rail button{padding:6px 0;gap:0}.identity{margin:auto;flex:0 0 17%;text-align:center}.rail svg{width:20px;height:20px}}
</style>
