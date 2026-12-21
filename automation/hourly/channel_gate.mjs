// 169 (9/11/2026): door of zzanime-respaldo. The signed pointers (channel.json of each channel) stay public: the
// help worker and old apps read them. The files with the links (indexes/, series/) need, once REQUIRE_SESSION is
// "true", a ZZAnime session (checked with the project's public ES256 keys, no secret) or the cloud's own key
// (X-ZZ-Cloud, for the publication check in run.py). CHANNEL_LIMIT slows down bulk copying per account.
import {quotaAllows,quotaReport,banSelf,quotaTally,linkAllows,oneLinkAllows,humanOk,QuotaUnavailable,hcaptchaVerify,hcaptchaMark,hcaptchaPassed,ownerCounter,netOf,resetOwnerConf} from './quota.mjs';
import {requiredVersions,versionAllows} from './app_version.mjs';
import {deviceCheck} from './device_sig.mjs';
import {kindOf,note} from './vigia.mjs';
export {Quota} from './quota.mjs';
// 21/12 (seguridad): a body is read with its limit (null = too big), never whole first and measured afterwards.
export async function textUpTo(request,limit){if(!request.body)return '';const reader=request.body.getReader(),parts=[];let total=0;
 for(;;){const {done,value}=await reader.read();if(done)break;total+=value.length;if(total>limit){await reader.cancel().catch(()=>{});return null;}parts.push(value);}
 const all=new Uint8Array(total);let at=0;for(const p of parts){all.set(p,at);at+=p.length;}return new TextDecoder().decode(all);}
const ISSUER='https://zavtyglqhcfriqnnukqw.supabase.co/auth/v1',JWKS=ISSUER+'/.well-known/jwks.json';
const PUBLIC=/^\/(?:(?:voe|extra|latino)\/)?channel(?:-v2)?\.json$/; // 23/11: channel-v2.json = same payload, new key
// 9/11: the editor's link-health view (owner_files.py), only for the editor owner with authenticator (zz_editor_access).
const OWNER=/^\/owner\/(?:help-status|dead-reports|jk-copy|fichas-jk|cloud-runs|semaforo|popular|link-health(?:-[0-9]{1,2})?)\.json$/;
// Public project key of the app (also inside the APK): lets the owner check run as the caller.
const SUPABASE_KEY='sb_publishable_33FCU_W4f4gR3a69SygtDQ_j3sG1A-m';
// R11-09 (18/11): a valid signature is not enough for a link: the session must still exist in Supabase (closed sessions and
// deleted accounts stop getting links within 60 s). «Could not check» is not «closed»: no link, retry later.
const aliveCache=new Map();
export async function sessionAlive(bearer,fetcher,now=Date.now()){if(!bearer)return false;const c=aliveCache.get(bearer);if(c&&now-c.at<60000)return c.ok;
 let ok;try{const r=await fetcher(ISSUER.replace('/auth/v1','')+'/rest/v1/rpc/library_session_valid',{method:'POST',headers:{apikey:SUPABASE_KEY,Authorization:'Bearer '+bearer,'Content-Type':'application/json'},body:'{}',redirect:'manual',signal:AbortSignal.timeout(6000)});
  if(r.status===401||r.status===403)ok=false;else if(r.status!==200)return null;else ok=(await r.text()).trim()==='true';}catch{return null;}
 if(aliveCache.size>5000)aliveCache.clear();aliveCache.set(bearer,{at:now,ok});return ok;}
let keys=null,keysAt=0,loading=null,kidRetryAt=0,refreshAfter=0,lastOk=false;
const b64url=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'==='.slice((s.length+3)%4)),c=>c.charCodeAt(0));
export function resetKeys(){keys=null;keysAt=0;loading=null;kidRetryAt=0;refreshAfter=0;lastOk=false;}
// 11/11 quinta revisión: a token signed with a key that is not in the cached set (Supabase rotated its keys) reloads
// the set once (shared by concurrent requests, at most every 30 s), and the set is only replaced once fully imported.
async function loadKeys(fetcher,now){
 if(!loading)loading=(async()=>{try{const r=await fetcher(JWKS,{signal:AbortSignal.timeout(8000)});if(r.status!==200)throw Error('JWKS');const set=await r.json();const next=new Map();for(const k of set.keys||[])if(k.kty==='EC'&&k.crv==='P-256'&&k.alg==='ES256'&&k.kid)next.set(k.kid,await crypto.subtle.importKey('jwk',{kty:'EC',crv:'P-256',x:k.x,y:k.y,ext:true},{name:'ECDSA',namedCurve:'P-256'},false,['verify']));keys=next;keysAt=now;}finally{loading=null;}})();
 return loading;
}
// 12/11 sexta revisión W6-01: every reload (expired cache or unknown kid) shares one 30 s pause, and a key set that
// cannot be read is «unavailable» (JwksUnavailable → 503 Retry-After), never «no session» (which forced a new login).
let tallyTick=0;const TALLY_EVERY=50;
// 12/11 décima revisión R10-01: which series each published file belongs to, read from our own signed channel and index
// (main, voe/ and extra/ each have their own). Cached per index version; a file that is not in the current index is 404.
const seriesMaps=new Map();
async function seriesOf(env,prefix,file){try{return await seriesOfIndex(env,prefix,file);}catch(e){if(e instanceof QuotaUnavailable)throw e;throw new QuotaUnavailable();}}
async function seriesOfIndex(env,prefix,file){
 const ch=await env.ASSETS.fetch(new Request('https://assets.local/'+prefix+'channel.json'));if(ch.status!==200)throw new QuotaUnavailable();
 const payload=JSON.parse((await ch.json()).payload),indexPath=String(payload.indexPath||'');if(!/^indexes\/[a-f0-9]{64}\.bin$/.test(indexPath))throw new QuotaUnavailable();
 let cached=seriesMaps.get(prefix);
 if(!cached||cached.index!==indexPath){const r=await env.ASSETS.fetch(new Request('https://assets.local/'+prefix+indexPath));if(r.status!==200)throw new QuotaUnavailable();
  const index=await r.json(),map=new Map(),byKey=new Map();for(const [key,entry] of Object.entries(index?.series||{}))if(/^[a-f0-9]{64}$/.test(key)&&typeof entry?.path==='string'){map.set(entry.path,key);byKey.set(key,entry.path);}
  cached={index:indexPath,map,byKey};seriesMaps.set(prefix,cached);}
 return file===null?cached:cached.map.get(file)||'';
}
// 17/11 (Robin, «enlace a enlace»): the servers of one chapter, read from the CURRENT publication's series file (never from
// the request). Each server's key is sha256(family + NUL + address), the id corrections already use to switch one off.
const EPISODE=/^https:\/\/jkanime\.net\/[A-Za-z0-9_-][A-Za-z0-9_.-]{0,150}\/[0-9]{1,5}\/$/,HEX=/^[a-f0-9]{64}$/,DOOR_PREFIX=['','voe','extra','latino'];
const parsedSeries=new Map();
const hexOf=async t=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(t)))].map(b=>b.toString(16).padStart(2,'0')).join('');
async function seriesLinks(env,prefix,seriesKey){
 let cached;try{cached=await seriesOfIndex(env,prefix,null);}catch{throw new QuotaUnavailable();}
 const file=cached.byKey.get(seriesKey);if(!file||!/^series\/[a-f0-9]{64}\.bin$/.test(file))return null;
 const id=prefix+file;if(parsedSeries.has(id))return parsedSeries.get(id);
 const r=await env.ASSETS.fetch(new Request('https://assets.local/'+prefix+file));if(r.status!==200)throw new QuotaUnavailable();
 const raw=new Uint8Array(await r.arrayBuffer());if(raw.length>4194304)return null;
 let text;try{text=await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).text();}catch{return null;}
 if(text.length>16777216)return null;const row=JSON.parse(text);if(!row||!Array.isArray(row.episodes))return null;
 const episodes=new Map();let total=0;
 for(const e of row.episodes){if(!e||typeof e.url!=='string'||!EPISODE.test(e.url))continue;const list=[];
  for(const [kind,group] of [['option',e.options],['extra',e.extraOptions],['download',e.downloads]])for(const o of Array.isArray(group)?group:[]){
   if(!o||typeof o.url!=='string'||!/^https:\/\/[^\s"'<>\\]{4,2000}$/.test(o.url)||typeof o.family!=='string'||typeof o.name!=='string')continue;
   const key=await hexOf(o.family+'\0'+o.url);if(list.some(x=>x.key===key))continue;
   list.push({key,kind,name:o.name.slice(0,60),family:o.family.slice(0,30),url:o.url,...(typeof o.lang==='string'&&/^(?:es-ES|es-LA)$/.test(o.lang)?{lang:o.lang}:{})});}
  total+=list.length;episodes.set(e.url,list);}
 const value={episodes,total:Math.max(1,total)};if(parsedSeries.size>=48)parsedSeries.delete(parsedSeries.keys().next().value);parsedSeries.set(id,value);return value;
}
export function resetDoor(){parsedSeries.clear();seriesMaps.clear();}
export function resetSeriesMaps(){seriesMaps.clear();}
export class JwksUnavailable extends Error{constructor(){super('JWKS unavailable');this.code='upstream_503';}}
async function refresh(fetcher,now){
 if(loading){try{await loading;lastOk=true;}catch{lastOk=false;}return lastOk?'ok':'down';}
 if(now<refreshAfter)return lastOk?'pause':'down';
 refreshAfter=now+30000;try{await loadKeys(fetcher,now);lastOk=true;}catch{lastOk=false;}return lastOk?'ok':'down';
}
async function publicKey(kid,fetcher,now){
 let fresh=false;
 if(!keys||now-keysAt>3600000){const r=await refresh(fetcher,now);if(r==='down'||!keys||now-keysAt>3600000)throw new JwksUnavailable();fresh=true;}
 if(!keys.has(kid)&&!fresh){const r=await refresh(fetcher,now);if(r==='down')throw new JwksUnavailable();}
 return keys.get(kid)||null;
}
export async function sessionUser(request,fetcher=(...a)=>globalThis.fetch(...a),now=Date.now()){return (await sessionInfo(request,fetcher,now)).sub;}
// 10/11: zz_new (claim added by the access-token hook, 031) marks accounts created in the last 7 days.
export async function sessionInfo(request,fetcher=(...a)=>globalThis.fetch(...a),now=Date.now()){const sub=await verifiedSub(request,fetcher,now);return {sub:sub?sub.sub:'',fresh:!!sub&&sub.fresh,sid:sub?sub.sid:''};}
async function verifiedSub(request,fetcher,now){
 const m=/^Bearer ([A-Za-z0-9_-]+)\.([A-Za-z0-9_-]+)\.([A-Za-z0-9_-]+)$/.exec(request.headers.get('Authorization')||'');if(!m)return '';
 try{
  const header=JSON.parse(new TextDecoder().decode(b64url(m[1]))),claims=JSON.parse(new TextDecoder().decode(b64url(m[2])));
  if(header.alg!=='ES256'||typeof header.kid!=='string')return '';
  const key=await publicKey(header.kid,fetcher,now);if(!key)return '';
  if(!await crypto.subtle.verify({name:'ECDSA',hash:'SHA-256'},key,b64url(m[3]),new TextEncoder().encode(m[1]+'.'+m[2])))return '';
  // 2 h grace: a phone back from sleep sends its last token before refreshing it.
  return claims.iss===ISSUER&&claims.role==='authenticated'&&claims.is_anonymous!==true&&typeof claims.sub==='string'&&claims.sub.length>0&&typeof claims.exp==='number'&&claims.exp*1000>now-60000&&(claims.nbf===undefined||typeof claims.nbf==='number'&&claims.nbf*1000<=now+60000)&&(claims.aud==='authenticated'||Array.isArray(claims.aud)&&claims.aud.includes('authenticated'))?/* 11/11 auditoría M-01: 1 min de tolerancia (la app 186+ renueva antes) */{sub:claims.sub,fresh:claims.zz_new===true,sid:typeof claims.session_id==='string'?claims.session_id:''}:''; // 01/12: sid = sesión (llave del aparato)
 }catch(e){if(e instanceof JwksUnavailable)throw e;return '';}
}
function same(a,b){if(!a||!b||a.length!==b.length)return false;let d=0;for(let i=0;i<a.length;i++)d|=a.charCodeAt(i)^b.charCodeAt(i);return d===0;}
const deny=(status,error)=>new Response(JSON.stringify({error}),{status,headers:{'Content-Type':'application/json','Cache-Control':'no-store'}});
async function owner(request,fetcher){
 const auth=request.headers.get('Authorization')||'';if(!/^Bearer [A-Za-z0-9._-]{20,4096}$/.test(auth))return false;
 try{const r=await fetcher(ISSUER.replace('/auth/v1','/rest/v1/rpc/zz_editor_access'),{method:'POST',headers:{apikey:SUPABASE_KEY,Authorization:auth,'Content-Type':'application/json'},body:'{}',redirect:'manual',signal:AbortSignal.timeout(10000)});
  if(r.status!==200)return false;const x=await r.json();return x?.allowed===true&&x?.aal2===true;}catch{return false;}
}
// 13/11 (Robin): hCaptcha of the "soy humano" page (zzanime.uk/humano). POST n=<challenge>&t=<hCaptcha token> marks the
// challenge once api.hcaptcha.com confirms it; GET ?n=<challenge> answers whether it was marked (the editor asks it). No
// session needed (the page has none); a solved hCaptcha only adds to a box that still has to be passed for that challenge.
const PAGE_ORIGIN='https://zzanime.uk';
async function humanRoute(request,env,fetcher){
 const cors={'Access-Control-Allow-Origin':PAGE_ORIGIN,'Vary':'Origin','Cache-Control':'no-store','Content-Type':'application/json'},answer=(x,status=200)=>new Response(JSON.stringify(x),{status,headers:cors});
 if(request.method==='OPTIONS')return new Response(null,{status:204,headers:{...cors,'Access-Control-Allow-Methods':'POST','Access-Control-Allow-Headers':'Content-Type','Access-Control-Max-Age':'600'}});
 if(request.method!=='GET'&&request.method!=='POST')return answer({ok:false},405);
 // 13/11 repaso: GET and POST from the internet are limited per connection (Cloudflare always sets CF-Connecting-IP there), so
 // nobody can spend the counter's daily budget with anonymous requests; the editor's binding call carries no IP.
 const ip=request.headers.get('CF-Connecting-IP')||'';
 if(env.CHANNEL_LIMIT&&ip){const {success}=await env.CHANNEL_LIMIT.limit({key:'h:'+ip});if(!success)return answer({ok:false,error:'slow_down'},429);}
 if(request.method==='GET')return answer({ok:await hcaptchaPassed({QUOTA:env.QUOTA},new URL(request.url).searchParams.get('n')||'')});
 let form;try{const text=await textUpTo(request,10000);if(text===null)return answer({ok:false},413);form=new URLSearchParams(text);}catch{return answer({ok:false},400);}
 const nonce=form.get('n')||'',token=form.get('t')||'';if(!/^[a-f0-9]{32}$/.test(nonce))return answer({ok:false},400);
 if(!await hcaptchaVerify(env,token,ip,fetcher))return answer({ok:false});
 return answer({ok:await hcaptchaMark(env,nonce)});
}
/** The verified token (owner() asked Supabase) carries when its authenticator code was entered (amr). */
function recentTotp(request){try{const p=JSON.parse(new TextDecoder().decode(b64url((request.headers.get('Authorization')||'').split('.')[1]||'')));
 return Array.isArray(p.amr)&&p.amr.some(x=>x&&x.method==='totp'&&Number(x.timestamp)*1000>Date.now()-600000);}catch{return false;}}
/** Owner action → counter admin path (whitelisted, validated); null when not allowed. */
export function adminPath(a){if(!a||typeof a!=='object')return null;const user=String(a.user||''),hours=Math.min(Math.max(parseInt(a.hours,10)||24,1),720);
 if(a.action==='ban-user'&&/^[0-9a-f-]{36}$/.test(user))return '/admin/ban?k=u:'+user+'&hours=6';
 if(a.action==='unban-user'&&/^[0-9a-f-]{36}$/.test(user))return '/admin/unban?k=u:'+user;
 if((a.action==='exempt-user'||a.action==='unexempt-user')&&/^[0-9a-f-]{36}$/.test(user))return '/admin/'+a.action.replace('-user','')+'?k=u:'+user;
 if(a.action==='ban-net'){const n=netOf(a.ip);return n?'/admin/ban?k=n:'+encodeURIComponent(n)+'&hours='+hours:null;}
 if(a.action==='unban-net'){const n=netOf(String(a.net||'').replace(/::$/,'::1'))||(/^[0-9.]{7,15}$/.test(String(a.net||''))?netOf(a.net):'');return n?'/admin/unban?k=n:'+encodeURIComponent(n):null;}
 if(a.action==='set'&&/^(?:cap|newcap|soft|burst|grant|ipcap|hcaptcha|lsoft|lburst|lcover|lmin|lfull|lcap|lnewcap|lipcap|lipsoft|lgrace|lchap|lban|lfast)$/.test(String(a.name||''))){const v=a.value===''||a.value==null?'':String(parseInt(a.value,10));if(v!==''&&!/^-?[0-9]{1,5}$/.test(v))return null;return '/admin/set?name='+a.name+'&value='+v;}
 return null;}
// 17/11 (Robin, web zzanime.uk/ver fase 1): the web player of zzanime.uk asks the same doors as the app, from the
// visitor's own browser (so the counter still sees the real connection). Only that origin, only these exact paths, only
// GET with the session headers; everything else keeps answering without CORS (browsers of other sites cannot read it).
const WEB_PATHS=/^\/(?:opciones|enlace|(?:(?:voe|extra|latino)\/)?(?:channel\.json|(?:indexes|lista)\/[a-z0-9]{1,64}\.bin))$/;
export async function handle(request,env,fetcher=(...a)=>globalThis.fetch(...a)){
 const path=new URL(request.url).pathname;
 if(request.headers.get('Origin')===PAGE_ORIGIN&&WEB_PATHS.test(path)){
  const cors={'Access-Control-Allow-Origin':PAGE_ORIGIN,'Vary':'Origin'};
  if(request.method==='OPTIONS')return new Response(null,{status:204,headers:{...cors,'Access-Control-Allow-Methods':'GET','Access-Control-Allow-Headers':'Authorization, X-ZZ-Human, X-ZZ-Device, X-ZZ-Sig','Access-Control-Max-Age':'600'}});
  if(request.method!=='GET')return deny(405,'method');
  const r=await inner(request,env,fetcher,true),h=new Headers(r.headers);for(const [k,v] of Object.entries(cors))h.set(k,v);
  return new Response(r.body,{status:r.status,headers:h});
 }
 return inner(request,env,fetcher,false);
}
async function inner(request,env,fetcher,web=false){
 const path=new URL(request.url).pathname;
 if(path==='/humano/h')return humanRoute(request,env,fetcher);
 // The daily-cap report also answers the cloud's own key (health_watch.py warns of new bans); never the other /owner/ files.
 if(path==='/owner/quota.json'){if(!same(request.headers.get('X-ZZ-Cloud')||'',env.CLOUD_KEY||'')&&!await owner(request,fetcher))return deny(403,'owner');try{const r=await quotaReport(env);return new Response(r.body,{status:r.status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'}});}catch{return deny(503,'quota');}}
 // 13/11 (Robin, grupo 2): owner controls from the editor. Owner with authenticator (zz_editor_access, checked by Supabase);
 // changing anything also needs the authenticator code of the last 10 minutes (amr of that same verified token).
 if(path==='/owner/admin'){if(!['GET','POST'].includes(request.method))return deny(405,'method');if(!await owner(request,fetcher))return deny(403,'owner');
  const answer=(x,status=200)=>new Response(JSON.stringify(x),{status,headers:{'Content-Type':'application/json','Cache-Control':'private, no-store'}});
  try{if(request.method==='GET'){
    // 14/11 (Robin): ?user=<id> → that account's activity (counts only); without it, the limits and network bans.
    const q=new URL(request.url).search,m=q.match(/^\?user=([0-9a-f-]{36})$/);if(q&&!m)return deny(400,'query');
    const r=await ownerCounter(env,m?'/admin/user?u='+m[1]:'/admin/state');return answer(r.body,r.status);}
   if(!recentTotp(request))return deny(401,'reauth');
   const text=await textUpTo(request,2048);if(text===null)return deny(413,'too_large');let a;try{a=JSON.parse(text);}catch{return deny(400,'json');}
   const plan=adminPath(a);if(!plan)return deny(400,'action');const r=await ownerCounter(env,plan);if(a.action==='set')resetOwnerConf();
   return answer({...r.body,apply:r.status===200?plan:null},r.status);}catch{return deny(503,'quota');}}
 if(path.startsWith('/owner/')){if(!OWNER.test(path))return deny(404,'not_found');if(!await owner(request,fetcher))return deny(403,'owner');const r=await env.ASSETS.fetch(request);return new Response(r.body,{status:r.status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'}});}
 // 10/11: how many apps still reach the channel by the old address (decides when to close it).
 // 12/11 octava revisión R8-01: this public, unauthenticated pointer only counts 1 request in TALLY_EVERY per instance, so
 // anonymous traffic cannot spend the counter that the series files need. The old/new figures are a rough estimate only
 // (novena revisión: deterministic sampling does not keep the exact ratio); do not close the old address on them alone.
 if(path==='/channel.json'&&!(request.headers.get('X-ZZ-Cloud'))&&++tallyTick%TALLY_EVERY===0){const h=new URL(request.url).hostname;if(h.endsWith('.workers.dev'))await quotaTally(env,'old');else if(h.endsWith('zzanime.uk'))await quotaTally(env,'new');}
 if(PUBLIC.test(path))return env.ASSETS.fetch(request);
 // 11/11 auditoría M-04: lo leído con la llave de la nube tampoco va a cachés compartidas.
 if(same(request.headers.get('X-ZZ-Cloud')||'',env.CLOUD_KEY||'')){const r=await env.ASSETS.fetch(request),h=new Headers(r.headers);h.set('Cache-Control','private, no-store');return new Response(r.body,{status:r.status,headers:h});}
 // 10/11 (app 177): the old workers.dev address only shows old apps the signed pointer (with the required update)
 // and serves the cloud's own check; links go only through zzanime.uk, where Cloudflare's rate limit applies.
 // 10/11 (179): the old address stays open: some networks block the brand-new zzanime.uk domain (app falls back here).
 let info;try{info=await sessionInfo(request,fetcher);}catch(e){if(e instanceof JwksUnavailable)return new Response(JSON.stringify({error:'unavailable',retry:true}),{status:503,headers:{'Content-Type':'application/json','Cache-Control':'private, no-store','Retry-After':'30'}});throw e;}
 const {sub:user,fresh}=info;
 if(!user&&env.REQUIRE_SESSION!=='false')return deny(401,'login'); // 11/11 A-03: cerrado salvo «false» explícito
 if(user&&env.CHANNEL_LIMIT){const {success}=await env.CHANNEL_LIMIT.limit({key:user});if(!success)return deny(429,'slow_down');}
 // 17/11 revisión de seguridad: with a session ONLY these exact shapes are served. Anything else (an encoded letter such as
 // /%73eries/, a double slash, other files) is 404, so no series file can be reached without going through the counter.
 if(!/^\/(?:opciones|enlace)$/.test(path)&&!/^\/(?:(?:voe|extra|latino)\/)?(?:indexes|lista|series)\/[a-z0-9]{1,64}\.bin$/.test(path))return deny(404,'not_found');
 // 01/12/2026 (Robin): apps below the editor's required version get no data (app_version.mjs); the web keeps working.
 // 11/12/2026: el relevo del editor no es una app y no manda versión: desde que la mínima pasó de 239/243 se le negaba todo y
 // «Series de JK» no abría. Solo pasa el dueño comprobado (zz_editor_access con autenticador); una app que diga su versión, nunca.
 if(!web&&!versionAllows(request,await requiredVersions(fetcher,ISSUER.replace('/auth/v1',''),SUPABASE_KEY))&&(request.headers.has('X-ZZ-App')||!await owner(request,fetcher)))return deny(426,'update_app');
 // 01/12/2026 (Robin, mejora 1): firma del aparato de esta sesión (device_sig.mjs, igual que en el editor). DEVICE_SIG
 // count = solo apunta quién firma, quién certifica y quién no; enforce = rechaza. Nunca bloquea por una caída.
 // 01/12 (Robin): el dueño del editor (con autenticador; su relevo de series y correcciones) no firma: pasa.
 if(user&&(await deviceCheck(request,env,{user,sid:info.sid,server:'enlaces',db:{url:ISSUER.replace('/auth/v1',''),key:SUPABASE_KEY},fetcher,web})).block&&!await owner(request,fetcher))return deny(401,'device');
 // 17/11 (Robin, «enlace a enlace»): /opciones = the servers of one chapter WITHOUT addresses (no quota); /enlace = ONE
 // address, after the per-link counter (oneLinkAllows) and, when it asks, «soy humano» for that very link. Off by default.
 if(path==='/opciones'||path==='/enlace'){
  if(env.LINK_DOOR!=='on')return deny(404,'not_found');
  if(!user)return deny(401,'login');
  const q=new URL(request.url).searchParams,p=q.get('p')||'',sk=q.get('s')||'',ep=q.get('e')||'',k=q.get('k')||'';
  if([...q.keys()].some(x=>!['p','s','e','k'].includes(x))||!DOOR_PREFIX.includes(p)||!HEX.test(sk)||!EPISODE.test(ep)||(path==='/enlace')!==HEX.test(k)||path==='/opciones'&&q.has('k')||path==='/enlace'&&!q.has('p'))return deny(400,'query');
  const json=(x,status=200)=>new Response(JSON.stringify(x),{status,headers:{'Content-Type':'application/json','Cache-Control':'private, no-store'}});
  try{
   // /opciones without p: every channel of the chapter at once (main, voe, extra, latino), each server says its p.
   if(path==='/opciones'&&!q.has('p')){const all=[],seen=new Set();for(const one of DOOR_PREFIX){let f=null;try{f=await seriesLinks(env,one?one+'/':'',sk);}catch{continue;} /* a channel not published (yet) is skipped */for(const o of f?.episodes.get(ep)||[])if(!seen.has(o.key)){seen.add(o.key);const {url,...rest}=o;all.push({...rest,p:one});}}
    return all.length?json({schema:1,options:all}):deny(404,'not_found');}
   const prefix=p?p+'/':'',found=await seriesLinks(env,prefix,sk),list=found?.episodes.get(ep);
   if(!list||!list.length)return deny(404,'not_found');
   if(path==='/opciones')return json({schema:1,options:list.map(({url,...o})=>({...o,p}))});
   const opt=list.find(o=>o.key===k);if(!opt)return deny(404,'not_found'); // unknown links are never counted nor served
   const alive=await sessionAlive((request.headers.get('Authorization')||'').replace(/^Bearer\s+/i,''),fetcher);if(alive===false)return deny(401,'login');if(alive===null)return new Response(JSON.stringify({error:'unavailable',retry:true}),{status:503,headers:{'Content-Type':'application/json','Cache-Control':'private, no-store','Retry-After':'30'}});
   const ip=request.headers.get('CF-Connecting-IP')||'',device=(request.headers.get('X-ZZ-Device')||'').toLowerCase(),token=request.headers.get('X-ZZ-Human')||'',out={};
   const r=await oneLinkAllows(env,{user,series:sk,key:k,total:found.total,fresh,device,ip,out,ban:()=>banSelf(ISSUER.replace('/auth/v1',''),SUPABASE_KEY,request.headers.get('Authorization'),fetcher),chapter:(/\/([0-9]{1,5})\/$/.exec(ep)||[])[1]||'',human:token?await humanOk(env,token,ip,fetcher):''});
   if(r==='human'&&!await owner(request,fetcher))return json({error:'human',...(out.challenge?{challenge:out.challenge}:{})},428);
   if(r==='limit')return deny(429,'daily_limit');
   return json({schema:1,key:opt.key,kind:opt.kind,name:opt.name,family:opt.family,url:opt.url,...(opt.lang?{lang:opt.lang}:{})});
  }catch(e){if(e instanceof QuotaUnavailable)return new Response(JSON.stringify({error:'unavailable',retry:true}),{status:503,headers:{'Content-Type':'application/json','Cache-Control':'private, no-store','Retry-After':'60'}});throw e;}
 }
 // 9/11: daily cap per account (and per IP without session) on the series files; abusive accounts are banned (quota.mjs, 028).
 // 17/11: once every app reads one link at a time, LEGACY_SERIES=closed stops serving whole series files to apps (the cloud
 // with its key was served above; the editor owner still reads them for corrections).
 if(env.LEGACY_SERIES==='closed'&&/^\/(?:(?:voe|extra|latino)\/)?series\//.test(path)&&!await owner(request,fetcher))return deny(410,'update_app');
 if(/^\/(?:(?:voe|extra|latino)\/)?series\//.test(path))try{
  const ip=request.headers.get('CF-Connecting-IP')||'',device=(request.headers.get('X-ZZ-Device')||'').toLowerCase(),ban=user?()=>banSelf(ISSUER.replace('/auth/v1',''),SUPABASE_KEY,request.headers.get('Authorization'),fetcher):null;
  // 10/11 (app 180): LINK_RULES "enforce" counts distinct series/films opened (reopening is free), asks "soy humano" (428)
  // from 50 a day or 5 in 10 minutes, caps at 150 (60 new accounts), bans at 300 attempts. Episode lists (/lista/) stay free.
  // Off until 180 is the required version: old apps download these files when opening a ficha.
  const main=path.startsWith('/series/'),prefix=(/^\/((?:voe|extra|latino)\/)/.exec(path)||[])[1]||'';
  // voe/ and extra/ hold the same series' extra servers: they keep the request cap (quotaAllows) so one tap is not counted 3 times.
  if(env.LINK_RULES==='enforce'&&user){const series=await seriesOf(env,prefix,path.slice(1+prefix.length));
   if(!series)return deny(404,'not_found'); // not in the current publication: never served uncounted
   const linkItem='s:'+series,token=request.headers.get('X-ZZ-Human')||'';
   const out={},r=await linkAllows(env,{user,fresh,device,ban,item:linkItem,out,ip,human:token?await humanOk(env,token,ip,fetcher):''});
   // 12/11 sexta revisión W6-02: the editor's web corrections read series through its relay and cannot show the box;
   // the editor owner with authenticator (aal2, checked with Supabase only at this point) is not asked.
   if(r==='human'&&!await owner(request,fetcher))return new Response(JSON.stringify({error:'human',...(out.challenge?{challenge:out.challenge}:{})}),{status:428,headers:{'Content-Type':'application/json','Cache-Control':'no-store'}});if(r==='limit')return deny(429,'daily_limit');}
  else{if(!await quotaAllows(env,{user,fresh,ip,device,ban}))return deny(429,'daily_limit');
   if(env.LINK_RULES==='count'&&user&&main)await linkAllows(env,{user,fresh,device,item:path});}
 }catch(e){if(e instanceof QuotaUnavailable)return new Response(JSON.stringify({error:'unavailable',retry:true}),{status:503,headers:{'Content-Type':'application/json','Cache-Control':'private, no-store','Retry-After':'120'}});throw e;}
 // 11/11 auditoría M-04: lo que necesita sesión nunca va a cachés compartidas.
 {const r=await env.ASSETS.fetch(request),h=new Headers(r.headers);h.set('Cache-Control','private, no-store');return new Response(r.body,{status:r.status,headers:h});}
}
// 09/12/2026 (Robin): after answering, suspicious refusals are written down in the editor's private register (vigia.mjs).
// It never changes or delays the answer; without the VIGIA binding it does nothing.
async function watch(request,env,response,fetcher){try{
 const cloud=request.headers.get('X-ZZ-Cloud')||'',cloudBad=!!cloud&&!!env.CLOUD_KEY&&!same(cloud,env.CLOUD_KEY);
 if(!env.VIGIA||!cloudBad&&![401,403,405,428,429].includes(response.status))return;
 const copy=response.clone();let user='';if(request.headers.get('Authorization'))try{user=(await sessionInfo(request,fetcher)).sub;}catch{return;}
 const kind=await kindOf(request,copy,{user,cloudBad});if(kind)await note(env.VIGIA,{kind,request,user,server:'enlaces'});
}catch{}}
export async function watched(request,env,ctx,fetcher=(...a)=>globalThis.fetch(...a)){
 const response=await handle(request,env,fetcher),job=watch(request,env,response,fetcher);if(ctx?.waitUntil)ctx.waitUntil(job);return response;
}
export default {fetch:(request,env,ctx)=>watched(request,env,ctx)};
