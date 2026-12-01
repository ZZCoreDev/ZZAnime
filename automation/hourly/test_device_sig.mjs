// 01/12/2026 (Robin, «mejora 1»: sesión atada al aparato): zzanime-respaldo comprueba la firma del aparato de la sesión
// (device_sig.mjs, copia idéntica de la del editor). count = apunta y nunca bloquea; enforce = rechaza; caída = no bloquea.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {generateKeyPairSync,sign} from 'node:crypto';
import {handle,resetKeys} from './channel_gate.mjs';
import {resetDeviceSig,sigMessage} from './device_sig.mjs';
const editorCopy=new URL('../../../../manual-publisher/device_sig.mjs',import.meta.url);
try{assert.equal(readFileSync(new URL('./device_sig.mjs',import.meta.url),'utf8'),readFileSync(editorCopy,'utf8'),'device_sig.mjs distinto del editor');}catch(e){if(e.code!=='ENOENT')throw e;} // en la nube no está el editor
const ISS='https://zavtyglqhcfriqnnukqw.supabase.co/auth/v1',W='w'.repeat(43),U='11111111-2222-4333-8444-555555555555',SID='22222222-3333-4444-8555-666666666666';
const pair=await crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},true,['sign','verify']),jwk=await crypto.subtle.exportKey('jwk',pair.publicKey);
const b64=x=>Buffer.from(typeof x==='string'?x:new Uint8Array(x)).toString('base64url');
const h=b64(JSON.stringify({alg:'ES256',kid:'k1'})),p=b64(JSON.stringify({iss:ISS,role:'authenticated',aud:'authenticated',sub:U,session_id:SID,exp:Math.floor(Date.now()/1000)+600}));
const t=h+'.'+p+'.'+b64(await crypto.subtle.sign({name:'ECDSA',hash:'SHA-256'},pair.privateKey,new TextEncoder().encode(h+'.'+p)));
const dev=generateKeyPairSync('ec',{namedCurve:'P-256'}),spki=dev.publicKey.export({type:'spki',format:'der'}).toString('base64');
const notes=[];let down=false;let ownerAuth='',ownerMode='ok';
const fetcher=async(url,init)=>{const u=String(url);
 if(u.includes('/rpc/zz_device_')){const a=JSON.parse(init.body);if(down)return new Response('',{status:503});if(a.p_worker!==W)return new Response('',{status:403});
  if(u.endsWith('zz_device_get'))return new Response(a.p_session===SID&&a.p_user===U?JSON.stringify({spki,level:'hardware',kind:'android'}):'null');
  if(u.endsWith('zz_device_note')){notes.push(a.p_server+':'+a.p_state+':'+a.p_app);return new Response('',{status:204});}}
 if(u.endsWith('/rpc/zz_editor_access')){if(ownerMode==='caida')throw Error('caída');if(ownerMode==='raro')return new Response('no es json');return init.headers.Authorization===ownerAuth?new Response(ownerMode==='aal1'?'{"allowed":true,"aal2":false}':'{"allowed":true,"aal2":true}'):new Response('{}',{status:400});}
 return new Response(JSON.stringify({keys:[{...jwk,alg:'ES256',kid:'k1'}]}));};
const env=mode=>({ASSETS:{fetch:()=>new Response('file')},REQUIRE_SESSION:'true',DEVICE_SIG:mode,DEVICE_DB_KEY:W});
const P='/series/'+'a'.repeat(64)+'.bin';
const sig=(path=P,time=Math.floor(Date.now()/1000),key=dev.privateKey)=>time+'.'+b64(sign('sha256',Buffer.from(sigMessage(String(time),'GET',path,SID)),key));
const get=(e,headers={},path=P)=>handle(new Request('https://respaldo.zzanime.uk'+path,{headers:{Authorization:'Bearer '+t,'X-ZZ-App':'m242',...headers}}),e,fetcher);
resetKeys();resetDeviceSig();
// count: todos reciben el archivo; queda apuntado cómo llegó cada uno
for(const x of [{},{'X-ZZ-Sig':sig()},{'X-ZZ-Sig':sig(P,undefined,generateKeyPairSync('ec',{namedCurve:'P-256'}).privateKey)},{'X-ZZ-Sig':sig(P,Math.floor(Date.now()/1000)-7200)}])
 assert.equal((await get(env('count'),x)).status,200);
assert.deepEqual(notes.sort(),['enlaces:hora:m242','enlaces:mala:m242','enlaces:ok:m242','enlaces:sin_firma:m242']);
// enforce: sin firma o con firma de otra ruta → 401 device; firma buena → archivo
assert.equal((await get(env('enforce'))).status,401);
assert.equal((await get(env('enforce'),{'X-ZZ-Sig':sig('/series/otra.bin')})).status,401);
assert.equal((await get(env('enforce'),{'X-ZZ-Sig':sig()})).status,200);
// off, o sin la llave del Worker: no se mira nada
notes.length=0;assert.equal((await get(env('off'))).status,200);assert.equal((await get({...env('enforce'),DEVICE_DB_KEY:''})).status,200);assert.equal(notes.length,0);
// base caída (llave aún sin leer): nunca bloquea
resetDeviceSig();down=true;assert.equal((await get(env('enforce'))).status,200);down=false;
// la web puede mandar la cabecera de la firma
const pre=await handle(new Request('https://respaldo.zzanime.uk/opciones',{method:'OPTIONS',headers:{Origin:'https://zzanime.uk'}}),env('count'),fetcher);
assert.match(pre.headers.get('Access-Control-Allow-Headers')||'',/X-ZZ-Sig/);
// el canal público sigue sin pedir nada
assert.equal((await handle(new Request('https://respaldo.zzanime.uk/channel.json'),env('enforce'),fetcher)).status,200);
// revisión de seguridad 01/12: cabeceras raras nunca rompen nada; en enforce no pasan
{const raros=['', 'x', '1.2', '9999999999.'+'A'.repeat(90), String(Math.floor(Date.now()/1000))+'.'+'A'.repeat(86), String(Math.floor(Date.now()/1000))+'.'+'%'.repeat(90),
  sig(P,Math.floor(Date.now()/1000)+3600), sig(P).replace('.',',')];
 for(const r of raros){resetDeviceSig();assert.equal((await get(env('count'),{'X-ZZ-Sig':r})).status,200,'count: '+r.slice(0,20));
  assert.equal((await get(env('enforce'),{'X-ZZ-Sig':r})).status,r===''?401:401,'enforce: '+r.slice(0,20));}
 // la firma de un archivo no vale para otro, ni con consulta añadida, ni para otra cuenta
 const otraCuenta=await (async()=>{const p2=b64(JSON.stringify({iss:ISS,role:'authenticated',aud:'authenticated',sub:'99999999-2222-4333-8444-555555555555',session_id:SID,exp:Math.floor(Date.now()/1000)+600}));return h+'.'+p2+'.'+b64(await crypto.subtle.sign({name:'ECDSA',hash:'SHA-256'},pair.privateKey,new TextEncoder().encode(h+'.'+p2)));})();
 assert.equal((await get(env('enforce'),{'X-ZZ-Sig':sig(P),Authorization:'Bearer '+otraCuenta})).status,401,'misma sesión con otra cuenta: su llave no existe');
 assert.equal((await get(env('enforce'),{'X-ZZ-Sig':sig(P)},P+'?a=1')).status,401,'consulta añadida');
 assert.equal((await get(env('enforce'),{'X-ZZ-Sig':sig(P+'?a=1')},P+'?a=1')).status!==401,true,'consulta firmada: pasa la firma');}
// el dueño del editor (con autenticador) pasa sin firma; los demás no
ownerAuth='Bearer '+t;assert.equal((await get(env('enforce'))).status,200,'dueño');ownerAuth='';assert.equal((await get(env('enforce'))).status,401,'no dueño');
// revisión: dueño sin autenticador, comprobación caída o respuesta rara → no pasa
for(const m of ['aal1','caida','raro']){ownerAuth='Bearer '+t;ownerMode=m;assert.equal((await get(env('enforce'))).status,401,'dueño '+m);}ownerAuth='';ownerMode='ok';
console.log('test_device_sig OK');
