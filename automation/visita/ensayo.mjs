// Ensayo de la vuelta atrás (Robin, 30/12/2026: «Sí, las cinco»). Una vez al mes, en una web de pruebas aparte (zzanime-ensayo), se
// publica una versión sana y luego una rota a propósito, y el MISMO código que vigila la web de verdad tiene que notar el fallo y
// volver a la sana. La web de Robin no se toca: la de pruebas solo lee sus archivos. Al acabar se queda cerrada (404).
import {round,cloudflare} from './mira.mjs';
export const DRILL='zzanime-ensayo',EVERY=30*864e5,ORIGIN='https://'+DRILL+'.zzcoredev.workers.dev';
/** The test web. sana = the published files; rota = the same with its main script broken; cerrada = nothing. */
export const code=mode=>`const MODE=${JSON.stringify(mode)};
export default {async fetch(q,env){const u=new URL(q.url),h={'X-Robots-Tag':'noindex','Cache-Control':'no-store'};
 if(u.pathname==='/ensayo')return new Response(MODE,{headers:h});
 if(MODE==='cerrada'||q.method!=='GET'||u.pathname.startsWith('/api/'))return new Response('',{status:404,headers:h});
 if(MODE==='rota'&&u.pathname==='/ver/ver.js')return new Response('esto está roto a propósito;',{headers:{...h,'Content-Type':'text/javascript; charset=utf-8'}});
 const r=await env.WEB.fetch(new Request('https://zzanime.uk'+u.pathname+u.search,{headers:{'User-Agent':q.headers.get('User-Agent')||'',Accept:q.headers.get('Accept')||'*/*'},redirect:'manual'})),n=new Response(r.body,r);n.headers.set('X-Robots-Tag','noindex');n.headers.set('Cache-Control','no-store');return n;}};`;
/** Publishes the test web in one of its three modes. It can only touch that Worker. */
export function uploader(account,token,fetcher=fetch){const base='https://api.cloudflare.com/client/v4/accounts/'+account+'/workers/scripts/'+DRILL,auth={Authorization:'Bearer '+token};
 const ok=async(r,what)=>{const j=await r.json().catch(()=>null);if(!r.ok||!j?.success)throw Error(what+' '+r.status);};
 return async mode=>{const f=new FormData();f.append('metadata',new Blob([JSON.stringify({main_module:'ensayo.mjs',compatibility_date:'2026-10-29',bindings:[{type:'service',name:'WEB',service:'zzanime-web'}]})],{type:'application/json'}));f.append('ensayo.mjs',new Blob([code(mode)],{type:'application/javascript+module'}),'ensayo.mjs');
  await ok(await fetcher(base,{method:'PUT',headers:auth,body:f,signal:AbortSignal.timeout(60000)}),'subida');await ok(await fetcher(base+'/subdomain',{method:'POST',headers:{...auth,'Content-Type':'application/json'},body:JSON.stringify({enabled:true,previews_enabled:false}),signal:AbortSignal.timeout(30000)}),'direccion');};}
/** Waits until the test web answers with that mode everywhere: eight questions at once, each on its own connection and one of them for a
 * real file, three times in a row (a new address or version takes a moment to reach every machine; until then some answer 404). */
export async function settled(mode,fetcher=fetch,wait=ms=>new Promise(r=>setTimeout(r,ms))){const one=async i=>{try{const r=await fetcher(ORIGIN+(i%2?'/mantenimiento.js?':'/ensayo?')+i,{headers:{Connection:'close'},signal:AbortSignal.timeout(10000)});return r.ok&&(i%2===1||await r.text()===mode);}catch{return false;}};
 for(let i=0,n=0;i<60;i++){n=(await Promise.all([0,1,2,3,4,5,6,7].map(k=>one(i*8+k)))).every(Boolean)?n+1:0;if(n===3)return true;await wait(3000);}return false;}
/** ok: true = it recovered; false = it did not (why); null = the rehearsal itself could not be done, so it says nothing. */
export async function drill({cf,upload,ready,visit,wait}){const live=async()=>{try{return await cf.live();}catch{return '';}};
 try{await upload('sana');if(!await ready('sana'))return {ok:null,why:'la web de pruebas no llegó a abrirse'};
  const first=await round({cf,visit,memory:{},wait}),good=await live();if(first.notice!==''||!good||first.memory.good!==good)return {ok:null,why:'la web de pruebas sana no pasó la visita'};
  await upload('rota');if(!await ready('rota'))return {ok:null,why:'la versión rota no llegó a salir'};const bad=await live();if(!bad||bad===good)return {ok:null,why:'no se distinguen las dos versiones'};
  const second=await round({cf,visit,memory:first.memory,wait});if(second.notice==='')return {ok:false,why:'no notó que la versión estaba rota'};
  if(await live()!==good)return {ok:false,why:'notó el fallo pero no volvió a la versión sana'};const after=await visit();
  return after.length&&!after.includes('lectura')?{ok:false,why:'volvió a la versión sana pero no funciona'}:{ok:true,why:''};
 }catch(e){return {ok:null,why:String(e?.message||e).slice(0,80)};}finally{await upload('cerrada').catch(()=>{});}}
export const drillFor=(account,token,visit,wait=ms=>new Promise(r=>setTimeout(r,ms)))=>drill({cf:cloudflare(account,token,fetch,DRILL),upload:uploader(account,token),ready:m=>settled(m),visit,wait});
/** Due: never done, done more than a month ago, or could not be done and a day has gone by. */
export const due=(d,now=Date.now())=>!(d?.at>0)||now-d.at>(d.ok===null?864e5:EVERY);
