import { onUnmounted, ref } from 'vue'

declare global {
  interface Window { lxSession?: (origin:string, value?:string|null) => Promise<string|undefined> }
}
export type PresenceStatus = 'online' | 'offline' | 'custom'
export type PublicConfig = {site_name:string; announcement:string; registration_enabled:boolean; max_upload_mb:number}
export const config = ref<PublicConfig>({site_name:'洛讯', announcement:'', registration_enabled:true, max_upload_mb:512})
type Profile = {id:number,username:string,status?:PresenceStatus,text?:string,role?:'admin'|'user'}
type Session = {user:Profile,access:string,refresh?:string}
type Handler = (type:string,data:any) => void
export const desktop = !!window.lxSession
export let serverBase = desktop ? localStorage.getItem('lx-origin') || 'http://127.0.0.1:8000' : location.origin
export const me = ref<Profile|null>(null)
export const online = ref(false)
// True only after an established connection drops or repeated attempts fail.
// The brief initial ticket + WebSocket handshake must not show a disconnect banner.
export const connectionLost = ref(false)
const handlers = new Set<Handler>()
let access = '', refresh = '', epoch = 0
let refreshing:Promise<void>|undefined
let socket:WebSocket|undefined, retry=0, attempt=0, pulse=0, everConnected=false, pingSent=0

export function onEvent(fn:Handler) {
  handlers.add(fn)
  onUnmounted(() => handlers.delete(fn))
}
function emit(type:string,data:any={}) { handlers.forEach(fn => fn(type,data)) }

async function decode<T>(r:Response):Promise<T> {
  const data = r.status === 204 ? undefined : await r.json().catch(()=>null)
  if (!r.ok) {
    const message = data?.detail || data?.error?.message || Object.values(data || {}).flat().join('；') || `请求失败 (${r.status})`
    throw Object.assign(new Error(message), {status:r.status})
  }
  return data
}

function request(path:string, init:RequestInit, token='') {
  const headers=new Headers(init.headers)
  if (token) headers.set('Authorization',`Bearer ${token}`)
  headers.set('X-LX-Client',desktop?'desktop':'web')
  return fetch(`${serverBase}/api/v1/${path}`, { ...init, headers, credentials:desktop?'omit':'same-origin',
    redirect:'error', signal:init.signal ?? AbortSignal.timeout(20000) })
}
const json = (method:string, body?:unknown):RequestInit => ({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})

async function renew() {
  const current=epoch
  const session=await decode<Session>(await request('auth/token/refresh',json('POST',{refresh})))
  if (current!==epoch || (me.value && me.value.id!==session.user.id)) throw Object.assign(Error('账号已切换'),{status:401})
  access=session.access
  if (!me.value) me.value=session.user
}
export async function raw(path:string,init:RequestInit={}):Promise<Response> {
  const version=epoch, token=access
  const r=await request(path,init,token)
  if (r.status!==401 || !me.value || version!==epoch) return r
  if (token===access) {
    try { await (refreshing ??= renew().finally(()=>{refreshing=undefined})) }
    catch (e:any) { if (e.status===401 && epoch===version) clear(); throw e }
  }
  if (version!==epoch) throw Error('登录已变更')
  return request(path,init,access)
}
export async function api<T=unknown>(path:string,method='GET',body?:unknown):Promise<T> {
  return decode<T>(await raw(path,json(method,body)))
}
export async function loadConfig() {
  try { config.value = await decode<PublicConfig>(await request('config', {method:'GET'})) } catch { /* keep defaults */ }
}
export async function login(origin:string,username:string,password:string,register:boolean) {
  if (desktop) {
    const url=new URL(origin)
    if (url.protocol!=='https:' && !(url.protocol==='http:' && ['127.0.0.1','localhost'].includes(url.hostname))) throw Error('远程服务器必须使用 HTTPS')
    serverBase=url.origin
  }
  const session=await decode<Session>(await request(register?'auth/register':'auth/login',json('POST',{username,password})))
  if(desktop){
    localStorage.setItem('lx-origin',serverBase)
    refresh=session.refresh!
    await window.lxSession?.(serverBase,refresh)
  }
  access=session.access; me.value=session.user; connect()
}
export async function restore() {
  if(desktop){refresh=await window.lxSession?.(serverBase)||''; if(!refresh)return}
  await renew(); connect()
}
function clear() {
  epoch++; teardown()
  access=refresh=''; online.value=false; connectionLost.value=false; everConnected=false; attempt=0; me.value=null
  void window.lxSession?.(serverBase,null)
}
export async function logout(){ await api('auth/logout','POST'); clear() }

function teardown() {
  clearTimeout(retry); clearInterval(pulse); retry=0; pulse=0; pingSent=0
  const old=socket; socket=undefined
  if(old){ old.onopen=null; old.onmessage=null; old.onclose=null; old.onerror=null; try{old.close()}catch{} }
}

async function connect() {
  const current=epoch
  if(!me.value)return
  clearTimeout(retry)
  if(socket && socket.readyState<=WebSocket.OPEN) return
  const later=()=>{
    if(current!==epoch)return
    online.value=false; clearInterval(pulse); pulse=0; pingSent=0
    attempt++
    // Never flash the banner during the first handshake; show it after a real drop
    // or when the first reconnect attempt also fails.
    if(everConnected || attempt>1) connectionLost.value=true
    clearTimeout(retry)
    retry=window.setTimeout(connect,Math.min(12000,600*2**Math.min(attempt,5))+Math.random()*400)
  }
  try {
    const {ticket}=await api<{ticket:string}>('realtime/ticket','POST')
    if (current!==epoch)return
    const ws=new WebSocket(serverBase.replace(/^http/,'ws')+'/ws/realtime')
    socket=ws
    ws.onopen=()=>{ if(socket===ws) ws.send(JSON.stringify({ticket})) }
    ws.onclose=()=>{
      if(socket!==ws || current!==epoch)return
      socket=undefined; later()
    }
    ws.onerror=()=>{ if(socket===ws){ try{ws.close()}catch{} } }
    ws.onmessage=e=>{
      if (epoch!==current || socket!==ws)return
      pingSent=0
      const {type,data}=JSON.parse(e.data)
      if(type==='hello'){ attempt=0; everConnected=true; connectionLost.value=false; online.value=true; emit('sync') }
      else if(type==='config.changed'){ config.value=data; emit(type,data) }
      else if(type!=='pong')emit(type,data)
    }
    clearInterval(pulse)
    pulse=window.setInterval(()=>{
      if(epoch!==current || socket!==ws)return
      // A late timer tick is not a dead link; require a missing reply to an actual ping.
      if(pingSent && Date.now()-pingSent>15000){ online.value=false; ws.close(); return }
      if(ws.readyState===WebSocket.OPEN){ pingSent=Date.now(); ws.send('{"type":"ping"}') }
    },12000)
  }catch{ if(current===epoch) later() }
}
function wake() {
  if(!me.value || online.value)return
  clearTimeout(retry); retry=0
  if(socket?.readyState===WebSocket.OPEN) pingSent=Date.now()
  connectionLost.value=false
  void connect()
}
window.addEventListener('offline',()=>{online.value=false;socket?.close()})
window.addEventListener('online',wake)
window.addEventListener('focus',wake)
document.addEventListener('visibilitychange',()=>{if(!document.hidden && me.value){wake();emit('sync')}})
window.setInterval(()=>{if(me.value && !document.hidden)emit('sync')},15000)
window.setInterval(()=>{if(!me.value && !document.hidden)void loadConfig()},8000)
