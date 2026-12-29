// Run only against the local test service. Real renderer and IPC, simulated file pickers.
const { app, BrowserWindow, dialog } = require('electron')
const fs = require('node:fs')
const path = require('node:path')
const { randomUUID, createHash } = require('node:crypto')
const { setTimeout: delay } = require('node:timers/promises')
const root = fs.mkdtempSync(path.join(app.getPath('temp'), 'lx-check-'))
app.setPath('userData', root)
const folder = process.argv.includes('--folder')
const library = process.argv.includes('--library')
const src = path.join(root, folder ? '实验数据' : 'synthetic.bin'), dst = path.join(root, folder ? '收到的目录' : 'received.bin')
const sample = Buffer.alloc(100 * 1024 * 1024, 97)
const digest = data => createHash('sha256').update(data).digest('hex')
const hash = digest(sample)
if (folder) {
  fs.mkdirSync(path.join(src, '组 A', '空目录'), {recursive:true})
  fs.writeFileSync(path.join(src, '组 A', 'sample.bin'), sample)
  fs.writeFileSync(path.join(src, 'sample.bin'), '')
} else fs.writeFileSync(src, sample)
dialog.showOpenDialog = async (_, options) => {
  if (!options.properties.includes(folder ? 'openDirectory' : 'openFile')) throw Error('wrong picker')
  return { canceled:false, filePaths:[src] }
}
dialog.showSaveDialog = async () => ({ canceled:false, filePath:dst })
const users = ['a','b'].map(letter=>({username:letter+randomUUID().slice(0,12),password:randomUUID()}))
async function post(route,body,token='') {
  const r=await fetch('http://127.0.0.1:8000/api/v1/'+route,{method:'POST',body:JSON.stringify(body),headers:{'X-LX-Client':'desktop','Content-Type':'application/json',Authorization:token?'Bearer '+token:''}})
  if(!r.ok) throw Error(`${route}: ${r.status}`)
  return r.status === 204 ? undefined : r.json()
}
require('./main.cjs')
app.once('browser-window-created', (_,win)=>{
  win.hide()
  win.webContents.once('did-finish-load',async()=>{
    const js=code=>win.webContents.executeJavaScript(code)
    const wait=async expr=>{
      for(let n=0;n<300;n++) { if(await js(expr))return; await delay(100) }
      throw Error('Timed out: '+expr+' '+await js(`document.querySelector('.signin [role=alert],.files .activity,.reconnecting')?.innerText`))
    }
    const login=async user=>{
      await wait(`!!document.querySelector('.signin .enter:enabled')`)
      await js(`document.querySelectorAll('.signin input').forEach((el,i)=>{el.value=${JSON.stringify(['http://127.0.0.1:8000',user.username,user.password])}[i];el.dispatchEvent(new Event('input'))});document.querySelector('.enter').click()`)
      await wait(`!!document.querySelector('.identity .live')`)
      await js(`document.querySelectorAll('.rail button')[${library ? 2 : 1}].click()`)
      if (library) {
        await wait(`!!document.querySelector('.sections')`)
        await js(`document.querySelector('.sections button:last-child').click()`)
      }
    }
    try {
      const [a,b]=await Promise.all(users.map(u=>post('auth/register',u)))
      const invite=await post('friends/requests',{to_user_id:b.user.id},a.access)
      await post(`friends/requests/${invite.id}/accept`,{},b.access)
      if (library) {
        const {id}=await post('spaces',{name:'资料库联调'},a.access)
        await post(`spaces/${id}/members`,{username:users[1].username},a.access)
        await post(`spaces/${id}/accept`,{},b.access)
      }
      await login(users[0])
      if (!library) {
      await wait(`!!document.querySelector('.files select:enabled option:nth-child(2)')`)
      await js(`const select=document.querySelector('.files select');select.selectedIndex=1;select.dispatchEvent(new Event('change'));`)
      }
      const buttons=library ? '.library .bar button' : '.dispatch button'
      const progress=library ? '.library .progress' : '.activity'
      await wait(`!!document.querySelector('${buttons}:enabled')`)
      await js(`const original=window.fetch; window.fetch=(url,...args)=>{if(String(url).endsWith('/chunks/12')){window.fetch=original;throw new TypeError('test interruption')}return original(url,...args)}; document.querySelectorAll('${buttons}')[${folder ? 1 : 0}].click()`)
      await wait(`!!document.querySelector('${progress} button')`)
      if(await js(`document.querySelector('progress')?.value`) !== 48*1024**2) throw Error('Expected 48 MiB checkpoint: '+await js(`document.querySelector('.activity').innerText`))
      await js(`document.querySelector('${progress} button').click()`)
      await wait(`document.querySelector('${progress}')?.innerText.includes('${library?'已共享':'已发送'}') && !document.querySelector('${progress} progress')`)
      await js(`document.querySelector('.rail button:last-child').click()`)
      await login(users[1])
      const button=library ? '.library article .actions button' : '.files article button'
      await wait(`!!document.querySelector('${button}:enabled')`)
      await js(`document.querySelector('${button}').click()`)
      await wait(library ? `document.querySelector('.library .progress')?.innerText.includes('已保存')` : `!!document.querySelector('.files .completed')`)
      if (folder) {
        const tree = base => fs.readdirSync(base, {recursive:true}).sort().map(name => {
          const file = path.join(base, name)
          return [name, fs.statSync(file).isDirectory() ? null : digest(fs.readFileSync(file))]
        })
        require('node:assert/strict').deepEqual(tree(dst), tree(src))
        console.log('folder_verified', JSON.stringify(tree(dst)))
      } else if(digest(fs.readFileSync(dst))!==hash) throw Error('disk digest mismatch')
      const events=fs.readFileSync(path.join(root,'transfer-events.jsonl'),'utf8').trim().split('\n').map(JSON.parse)
      const next=events.slice(events.findIndex(x=>x.action==='interrupt')+1).find(x=>x.action==='request')
      if(next?.offset!==48*1024**2) throw Error('incorrect resume offset')
      console.log(JSON.stringify({event:'desktop_verified',sha256:hash,bytes:sample.length,resumed:next.offset,events}))
      app.exit(0)
    } catch(e){console.error(e.message);app.exit(1)}
    finally { for(const f of [src,dst]) if(fs.existsSync(f)) fs.rmSync(f, {recursive:true}) }
  })
})
