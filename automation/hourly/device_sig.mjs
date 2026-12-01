// 01/12/2026 (Robin, «mejora 1»: sesión atada al aparato). Comprobación de la firma de cada petición de datos con la llave
// que registró ESA sesión (SQL 082, zz_device_get). Se usa igual en zzanime-editor (worker.mjs, fichas) y en
// zzanime-respaldo (channel_gate.mjs, enlaces): las dos copias de este archivo deben ser idénticas.
// Cabecera X-ZZ-Sig: "<segundos unix>.<firma base64url>" de "zz1\n<segundos>\n<MÉTODO>\n<ruta+consulta>\n<session_id>"
// (ECDSA P-256 SHA-256; la app manda DER, el navegador 64 bytes r||s: valen las dos).
// Interruptor DEVICE_SIG: off (nada) → count (solo apunta, nunca bloquea) → enforce (rechaza lo que no firma bien).
// DEVICE_LEVEL=hardware (solo con enforce): las apps tienen que estar certificadas en chip (las webs, solo desde zzanime.uk).
// Un fallo leyendo la llave nunca bloquea (una caída no deja a nadie sin ver). Llaves en caché 10 min por instancia.
export const WINDOW_S=600;
const TTL=600000,NOTE_TTL=600000;
let keys=new Map(),notes=new Map();
export function resetDeviceSig(){keys=new Map();notes=new Map();}
/** 02/12: tras registrar la llave de una sesión, esta instancia la vuelve a leer en la siguiente petición. */
export function forgetKey(user,sid){keys.delete(user+'|'+sid);}
export const sigMessage=(time,method,pathq,sid)=>'zz1\n'+time+'\n'+method+'\n'+pathq+'\n'+sid;
const b64u=s=>{const t=s.replace(/-/g,'+').replace(/_/g,'/');return Uint8Array.from(atob(t+'==='.slice((t.length+3)%4)),c=>c.charCodeAt(0));};
/** DER ECDSA signature → 64-byte r||s (P-256); 64 bytes are taken as already raw; null when malformed. */
export function rawSig(u){
 if(u.length===64)return u;
 if(u.length<8||u[0]!==0x30||u[1]!==u.length-2)return null;
 const out=new Uint8Array(64);let p=2;
 for(const off of [0,32]){if(u[p]!==2)return null;const n=u[p+1];let v=u.subarray(p+2,p+2+n);if(p+2+n>u.length)return null;p+=2+n;
  while(v.length>32&&v[0]===0)v=v.subarray(1);if(v.length>32)return null;out.set(v,off+32-v.length);}
 return p===u.length?out:null;
}
async function rpc(db,fetcher,name,args){
 const r=await fetcher(db.url+'/rest/v1/rpc/'+name,{method:'POST',headers:{apikey:db.key,'Content-Type':'application/json'},body:JSON.stringify(args),redirect:'manual',signal:AbortSignal.timeout(4000)});
 if(r.status!==200&&r.status!==204)throw Error('device rpc '+r.status);const t=await r.text();return t?JSON.parse(t):null;
}
/** {key:CryptoKey, level, kind} | null (no key for this session) | undefined (could not be read). */
async function keyFor(env,db,fetcher,user,sid,now,retry){
 const id=user+'|'+sid,hit=keys.get(id);
 if(hit&&now-hit.at<TTL&&!(retry&&hit.v===null&&now-hit.at>5000))return hit.v; // 02/12: una sesión que firma y aún no se conocía se vuelve a mirar a los 5 s
 let v;try{const d=await rpc(db,fetcher,'zz_device_get',{p_worker:env.DEVICE_DB_KEY,p_session:sid,p_user:user});
  if(d&&typeof d.spki==='string'){const spki=b64u(d.spki);v={key:await crypto.subtle.importKey('spki',spki,{name:'ECDSA',namedCurve:'P-256'},false,['verify']),level:String(d.level||''),kind:String(d.kind||'')};}
  else v=null;}catch{return hit?hit.v:undefined;}
 if(keys.size>5000)keys.clear();keys.set(id,{at:now,v});return v;
}
async function note(env,db,fetcher,user,sid,server,state,app,now){
 const id=server+'|'+sid+'|'+state,n=notes.get(id);
 if(n&&now-n.at<NOTE_TTL){n.hits++;return;}
 if(notes.size>5000)notes.clear();notes.set(id,{at:now,hits:0});
 try{await rpc(db,fetcher,'zz_device_note',{p_worker:env.DEVICE_DB_KEY,p_session:sid,p_user:user,p_server:server,p_state:state,p_app:app,p_hits:(n?n.hits:0)+1});}catch{/* solo estadística */}
}
const SID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
/** Checks the request signature. {state, level, block}. state: off | error | ok | mala | hora | sin_firma | sin_llave. */
export async function deviceCheck(request,env,{user,sid,server,db,fetcher=(...a)=>globalThis.fetch(...a),now=Date.now(),web=false}){
 const mode=env.DEVICE_SIG;if(mode!=='count'&&mode!=='enforce'||!env.DEVICE_DB_KEY||!user||!SID.test(sid||''))return {state:'off',level:'',block:false};
 try{
  const h=request.headers.get('X-ZZ-Sig')||'',m=/^([0-9]{9,11})\.([A-Za-z0-9_-]{80,100})$/.exec(h);
  const tag=String(request.headers.get('X-ZZ-App')||''),app=web?'w':(/^[mt][0-9]{1,6}$/.test(tag)?tag:'');
  const k=await keyFor(env,db,fetcher,user,sid,now,!!h);
  if(k===undefined)return {state:'error',level:'',block:false};
  let state;
  if(!h)state='sin_firma'; // también app antigua o programa sin llave
  else if(!k)state='sin_llave';
  else if(!m)state='mala';
  else if(Math.abs(Number(m[1])-now/1000)>WINDOW_S)state='hora';
  else{const u=new URL(request.url),sig=rawSig(b64u(m[2]));
   state=sig&&await crypto.subtle.verify({name:'ECDSA',hash:'SHA-256'},k.key,sig,new TextEncoder().encode(sigMessage(m[1],request.method,u.pathname+u.search,sid)))?'ok':'mala';}
  await note(env,db,fetcher,user,sid,server,state,app,now);
  const level=k?k.level:'';let block=false;
  if(mode==='enforce'){block=state!=='ok';
   if(!block&&k.kind==='web'&&request.headers.get('Origin')!=='https://zzanime.uk')block=true;
   if(!block&&env.DEVICE_LEVEL==='hardware'&&k.kind!=='web'&&level!=='hardware')block=true;}
  return {state,level,block};
 }catch{return {state:'error',level:'',block:false};}
}
