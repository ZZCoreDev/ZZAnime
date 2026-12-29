// Visitante de prueba (Robin, 29/12/2026: «prepara todas»): un navegador de verdad abre lo que está publicado y hace lo que haría
// cualquiera: ver la entrada, entrar, buscar, abrir una ficha y verla (30/12: arranca en castellano, «Siguiente», cambiar de servidor). Los archivos son los publicados; la cuenta y los datos son
// inventados y se contestan aquí mismo: no entra con ninguna cuenta, no toca la base y no cuenta como visita.
const uuid=n=>'44444444-4444-4444-8444-'+String(n).padStart(12,'0'),b64=x=>Buffer.from(JSON.stringify(x)).toString('base64url'),AGENT='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36';
const PIXEL=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==','base64');
const FICHAS=['Zorro de prueba','Película de prueba','Otra de prueba'].map((title,i)=>({id:uuid(i+1),publishedAt:new Date(Date.now()-i*864e5).toISOString(),version:String(i+1).repeat(64),episodeNumbers:i===1?[1]:[1,2,3],body:{title,kind:i===1?'movie':'series',year:2024,synopsis:'Una historia inventada para comprobar que todo se abre.',languages:['es-ES'],genres:['aventura'],episodes:[]}}));
// Three servers per chapter, on purpose not in order: Spanish from Spain comes last and has to be the one that starts.
const SERVERS=[['Streamwish','es-LA','1'],['Mp4upload','sub','2'],['Mp4upload','es-ES','3']].map(([name,language,d])=>({name,language,key:d.repeat(64)})),video=(n,d)=>'https://www.mp4upload.com/embed-prueba0cap'+n+'s'+d+'.html';
/** The part that weighs in real life: a catalogue as long as ours. */
const LONG=Array.from({length:5000},(_,i)=>['Serie inventada número '+i,'https://jkanime.net/serie-inventada-'+i+'/','',1980+i%46,'Una historia inventada, la número '+i+'.',i%9?'Serie':'Pelicula']);
const session=aal=>{const now=Math.floor(Date.now()/1000),user={id:uuid(501),aud:'authenticated',role:'authenticated',email:'synthetic@example.invalid',user_metadata:{name:'Prueba'},factors:[{id:'f',factor_type:'totp',status:'verified',friendly_name:'Editor',created_at:'2026-01-01T00:00:00Z'}]};
 return {access_token:[b64({alg:'HS256',typ:'JWT'}),b64({sub:user.id,role:'authenticated',aal,exp:now+3600,session_id:uuid(502)}),'x'].join('.'),refresh_token:'x',token_type:'bearer',expires_in:3600,expires_at:now+3600,user};};
/** Addresses of ours that are not files: they are answered here. */
const LIVE=/^\/(?:api\/|mudanzas$)/;
/** What the page asks for, invented. undefined = there is no such thing (404). */
function answer(url,body,state){const p=url.pathname,last=p.split('/').pop();
 if(/\.supabase\.co$/.test(url.hostname)){
  if(last==='token'){state.aal='aal1';return session('aal1');}if(last==='user')return session(state.aal).user;if(last==='challenge')return {id:'c',expires_at:Date.now()/1000+60};if(last==='verify'){state.aal='aal2';return session('aal2');}if(last==='settings')return {external:{google:true}};
  if(last==='zz_editor_access')return {allowed:true,aal2:state.aal==='aal2',deliveryReady:true};
  if(last==='zz_editor')return body?.p_action==='get'?{...FICHAS.find(f=>f.id===body.p_id),title:FICHAS.find(f=>f.id===body.p_id)?.body.title,revision:1,published:true,body:FICHAS.find(f=>f.id===body.p_id)?.body}:FICHAS.map(f=>({id:f.id,title:f.body.title,kind:f.body.kind,published:true,revision:1,updatedAt:f.publishedAt,createdAt:f.publishedAt}));
  return p.includes('/rpc/')?null:[];}
 if(p==='/mudanzas')return {schema:1,items:[]};if(p==='/api/catalogue-all')return {schema:1,items:FICHAS};if(p==='/api/corrections-lite'||p==='/api/corrections')return {schema:1,items:[]};if(p==='/api/web-catalogue')return [...(state.largo?LONG:[]),['Serie de prueba','https://jkanime.net/serie-de-prueba/','',2020,'Otra historia inventada.','Serie']];
 if(p==='/api/app-settings')return {schema:1,revision:1,body:{featured:[],homeOrder:['continue','latest','films','seriesEs','recommend']}};if(p==='/api/listas')return {schema:1,ended:{},news:[]};if(p==='/api/estrenos')return {schema:1,shows:[]};
 const o=/^\/api\/opciones-ficha\/([0-9a-f-]{36})\/([1-3])$/.exec(p);if(o)return {schema:1,options:SERVERS};const l=/^\/api\/enlace-ficha\/([0-9a-f-]{36})\/([1-3])\/([1-3])\3{63}$/.exec(p);if(l)return {key:l[3].repeat(64),url:video(l[2],l[3])};
 const t=/^\/api\/titles\/(.+)$/.exec(p);if(t){const f=FICHAS.find(f=>f.id===t[1]);return f&&{schema:1,...f};}return undefined;}
/** A page where only the published files are real. */
async function page(browser,origin,{movil=false,dentro=false,largo=false}={}){
 const state={aal:'aal1',largo},errors=[],unread=[],ctx=await browser.newContext({userAgent:AGENT,viewport:movil?{width:390,height:844}:{width:1280,height:850},isMobile:movil,hasTouch:movil,locale:'es-ES',reducedMotion:'reduce',serviceWorkers:'block'});
 await ctx.route('**/*',async route=>{const q=route.request(),u=new URL(q.url()),own=u.origin===origin,cors={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'*','Access-Control-Allow-Methods':'*'};
  try{if(own&&!LIVE.test(u.pathname)){if(q.method()!=='GET')return await route.fulfill({status:204,body:''});return await route.continue();}
   if(q.method()==='OPTIONS')return await route.fulfill({status:204,headers:cors,body:''});if(q.resourceType()==='image')return await route.fulfill({status:200,contentType:'image/png',headers:cors,body:PIXEL});
   if(!own&&q.resourceType()==='document')return await route.fulfill({status:200,contentType:'text/html',body:'<!doctype html><title>Vídeo de prueba</title>'});
   let body=null;try{body=q.postDataJSON();}catch{}const x=answer(u,body,state);if(x===undefined)return await route.fulfill({status:404,contentType:'application/json',headers:cors,body:'{}'});return await route.fulfill({status:200,contentType:'application/json',headers:cors,body:JSON.stringify(x)});
  }catch{}});
 if(dentro)await ctx.addInitScript(s=>{try{if(!localStorage.getItem('zz.sesion'))localStorage.setItem('zz.sesion',s);}catch{}},JSON.stringify(session('aal1')));
 const p=await ctx.newPage();p.setDefaultTimeout(40000);p.on('pageerror',e=>errors.push(String(e.message).slice(0,160)));p.on('dialog',d=>d.accept('123456').catch(()=>{}));
 // A file of ours that did not arrive (a lost connection) says nothing about the version: the visit does not count.
 p.on('requestfailed',r=>{const u=new URL(r.url()),e=r.failure()?.errorText||'';if(u.origin===origin&&!LIVE.test(u.pathname)&&!/ERR_ABORTED|BLOCKED/.test(e))unread.push(e);});
 p.on('response',r=>{const u=new URL(r.url());if(u.origin===origin&&!LIVE.test(u.pathname)&&[403,429].includes(r.status()))unread.push(r.status());else if(u.origin===origin&&!LIVE.test(u.pathname)&&r.status()>=400&&u.pathname!=='/favicon.ico')errors.push(r.status()+' '+u.pathname);});
 return {p,ctx,errors,unread};}
/** Runs the steps in order and says the first one that did not work. '' = all well; 'lectura' = the page could not be read. */
async function walk(v,name,steps){let at='';try{for(const [what,step] of steps){at=what;await step(v.p);}if(v.errors.length)return v.unread.length?'lectura':name+': error en la página ('+v.errors[0]+')';return '';}
 catch(e){if(process.env.VISITA_DETALLE)console.error(name,at,String(e?.message).slice(0,90),v.unread);return v.unread.length||/ERR_(?:NAME|INTERNET|CONNECTION|TIMED|NETWORK|ADDRESS|SSL)|net::ERR_ABORTED/.test(String(e?.message))?'lectura':name+': no pudo '+at+(v.errors.length?' ('+v.errors[0]+')':'');}
 finally{if(process.env.CAPTURAS)await v.p.screenshot({path:process.env.CAPTURAS+'/visita-'+name.replace(/\W+/g,'-')+'.png'}).catch(()=>{});await v.ctx.close().catch(()=>{});}}
const visible=(p,sel)=>p.waitForSelector(sel,{state:'visible'}),open=(origin,path)=>async p=>{const r=await p.goto(origin+path,{waitUntil:'load',timeout:40000});if(!r||r.status()>=400)throw Error('HTTP '+(r?.status()||0));};
const seen=(p,sel,text)=>p.waitForFunction(HAS,[sel,text]);
/** Like a person: does it again every little while until what should come out comes out. */
async function insist(p,act,done,arg,ms=40000){const end=Date.now()+ms;let last;for(;;){try{await act();}catch(e){last=e;}try{await p.waitForFunction(done,arg,{timeout:4000});return;}catch(e){last=e;}if(Date.now()>end)throw last;}}
/** «¿Quién está viendo?» may come out a little after Inicio: whenever it asks, it answers. */
const who=p=>p.evaluate(()=>{if(document.documentElement.classList.contains('eligiendo-perfil'))document.querySelector('[data-perfil=cuenta]')?.click();});
const inside=p=>insist(p,()=>who(p),()=>{const i=document.querySelector('#inicio');return !document.documentElement.classList.contains('eligiendo-perfil')&&i&&!i.hidden&&i.querySelector('.poster')&&i.getClientRects().length>0;});
const HAS=([s,t])=>[...document.querySelectorAll(s)].some(b=>b.getClientRects().length&&(b.title+' '+b.textContent).includes(t)),FICHA=()=>{const f=document.querySelector('#ficha');return f&&!f.hidden&&f.textContent.includes('Zorro de prueba')&&f.textContent.includes('Una historia inventada');};
/** The player shows this very video, and says so with the chapter in its title. */
const PLAYS=([url,n])=>{const r=document.querySelector('#reproductor'),v=document.querySelector('#video');return r&&!r.hidden&&v&&v.src.split(/[?#]/)[0]===url&&new RegExp('(?:^|\\D)'+n+'(?:\\D|$)').test(document.querySelector('#rep-titulo').textContent);};
const tap=(p,sel,opt)=>p.locator(sel,opt).first().click({timeout:3000}),plays=(n,d,act)=>p=>insist(p,async()=>{if(!await p.evaluate(PLAYS,[video(n,d),n]))await act(p);},PLAYS,[video(n,d),n]);
const WATCH=[['poner el capítulo 1 en castellano',plays(1,3,p=>tap(p,'#capitulos button',{hasText:/(?:^|\D)1(?:\D|$)/}))],['pasar al capítulo siguiente',plays(2,3,p=>tap(p,'#rep-siguiente'))],
 ['cambiar de servidor',plays(2,1,async p=>{const s=p.locator('#rep-servidor');if(await s.isVisible())await s.selectOption({index:2},{timeout:3000});else await p.locator('#servidores button').nth(1).click({timeout:3000});})],
 ['volver a la ficha',p=>insist(p,async()=>{if(!await p.evaluate(FICHA))await tap(p,'#rep-ficha');},FICHA)]];
export async function visitWeb(browser,origin){const out=await Promise.all([
 page(browser,origin).then(v=>walk(v,'entrada',[['abrir la página de entrada',open(origin,'/ver/')],['ver el botón de Google',p=>visible(p,'button:has-text("Google")')]])),
 ...[false,true].map(movil=>page(browser,origin,{movil,dentro:true}).then(v=>walk(v,movil?'móvil':'ordenador',[['abrir la web',open(origin,'/ver/')],['llegar a Inicio con sus series',inside],
  ['buscar una serie',p=>insist(p,async()=>{await who(p);if(!await p.locator('#buscar').isVisible())await p.locator('#buscar-abrir,[aria-controls=buscar],button[aria-label^=Buscar]').first().click({timeout:3000});await p.locator('#buscar').fill('',{timeout:3000});await p.locator('#buscar').fill('zorro de prueba',{timeout:3000});},HAS,['#rejilla .poster','Zorro de prueba'])],
  ['abrir su ficha',p=>insist(p,async()=>{await who(p);if(!await p.evaluate(FICHA))await p.locator('#rejilla .poster',{hasText:'Zorro de prueba'}).first().click({timeout:3000});},FICHA)],...WATCH]))),
 page(browser,origin).then(v=>walk(v,'reto',[['abrir el reto diario',open(origin,'/reto/')],['ver el juego',async p=>p.waitForFunction(()=>[...document.querySelectorAll('input,button')].filter(b=>b.getClientRects().length)  .length>=2,null,{timeout:40000})]]))]);return out.filter(Boolean);}
export async function visitEditor(browser,origin){const out=await Promise.all([false,true].map(movil=>page(browser,origin,{movil}).then(v=>walk(v,movil?'editor en móvil':'editor',[['abrir la entrada del editor',open(origin,'/')],
 ['entrar',async p=>{await p.fill('#username','prueba');await p.fill('#password','Synthetic-only');await p.click('#login-form button');await visible(p,'#mfa');await p.fill('#code','123456');await p.click('#mfa-form button');await visible(p,'#workspace');}],
 ['ver sus fichas',async p=>{await p.evaluate(()=>document.getElementById('tab-mine').click());await p.fill('#drafts-search','zorro');await seen(p,'#drafts button','Zorro de prueba');}],
 ['abrir una ficha',async p=>{await p.locator('#drafts button',{hasText:'Zorro de prueba'}).first().click();await p.waitForFunction(()=>document.querySelector('#title')?.value==='Zorro de prueba');}]]))));return out.filter(Boolean);}
/** Milliseconds from opening the web with the session started until Inicio is there with its series, on a machine four times slower
 *  than this one (a cheap phone) and with a whole catalogue. 0 = could not be measured. */
export async function speed(browser,origin){const v=await page(browser,origin,{movil:true,dentro:true,largo:true});try{
 await v.ctx.addInitScript(()=>{const t=setInterval(()=>{const i=document.querySelector('#inicio');if(i&&!i.hidden&&i.querySelector('.poster')&&i.getClientRects().length){window.__listo=performance.now();clearInterval(t);}},10);});
 const c=await v.ctx.newCDPSession(v.p);await c.send('Emulation.setCPUThrottlingRate',{rate:4});await v.p.goto(origin+'/ver/',{waitUntil:'commit',timeout:30000});
 const ms=await (await v.p.waitForFunction(()=>window.__listo||0,null,{timeout:30000})).jsonValue();return v.unread.length?0:Math.round(ms);}catch{return 0;}finally{await v.ctx.close().catch(()=>{});}}
export const median=l=>{const s=l.filter(n=>n>0).sort((a,b)=>a-b);return s.length?s.length%2?s[s.length>>1]:Math.round((s[s.length/2-1]+s[s.length/2])/2):0;};
/** When something could not be read, the visit is made again. */
const again=visit=>async(browser,origin,times=3)=>{let out=[];for(let i=0;i<times;i++){if(i)await new Promise(r=>setTimeout(r,4000));out=await visit(browser,origin);if(!out.includes('lectura'))break;}return out;};
export const VISITS={web:again(visitWeb),editor:again(visitEditor)},ORIGINS={web:'https://zzanime.uk',editor:'https://editor.zzanime.uk'};
