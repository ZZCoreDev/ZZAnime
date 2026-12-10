// 10/12/2026 (Robin/Xero): «soy humano» menos estricto, por la puerta real + contador real (SQLite en memoria):
// probar servidores del MISMO capítulo no pide la casilla; tras pasarla, un rato sin volver a pedirla; los topes siguen.
import assert from 'node:assert/strict';
import {gzipSync} from 'node:zlib';
import {createHash} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';
import {handle,resetKeys,resetDoor} from './channel_gate.mjs';
import {Quota,forgetBans,quizTarget} from './quota.mjs';
const ISS='https://zavtyglqhcfriqnnukqw.supabase.co/auth/v1';
const pair=await crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},true,['sign','verify']),jwk=await crypto.subtle.exportKey('jwk',pair.publicKey);
const b64=x=>Buffer.from(typeof x==='string'?x:new Uint8Array(x)).toString('base64url');
async function token(c){const h=b64(JSON.stringify({alg:'ES256',kid:'k1'})),p=b64(JSON.stringify(c));return h+'.'+p+'.'+b64(await crypto.subtle.sign({name:'ECDSA',hash:'SHA-256'},pair.privateKey,new TextEncoder().encode(h+'.'+p)));}
const sha=t=>createHash('sha256').update(t).digest('hex');
let db;function quota(){db=new DatabaseSync(':memory:');const state={storage:{sql:{exec(q,...b){const s=db.prepare(q);if(/^\s*select/i.test(q)){const rows=s.all(...b);return {toArray:()=>rows};}s.run(...b);return {toArray:()=>[]};}}}};
 const obj=new Quota(state);return {idFromName:n=>n,get:()=>({fetch:u=>obj.fetch(new Request(u))})};}
// publication: 8 series of 4 chapters x 3 servers (12 links each) in the main channel, one in latino/
const files=new Map(),index={'':{},'latino/':{}};
const series=n=>'https://jkanime.net/serie-'+n+'/',link=(n,c,v)=>'https://voe.sx/e/s'+n+'c'+c+'v'+v+'abcdef';
function publish(prefix,n){const row={schema:1,series:series(n),episodes:[1,2,3,4].map(c=>({url:series(n)+c+'/',options:[0,1,2].map(v=>({family:'voe',name:'VOE',url:link(n,c,v),...(prefix?{lang:'es-LA'}:{})}))}))};
 const packed=gzipSync(Buffer.from(JSON.stringify(row))),path='series/'+sha(packed)+'.bin';files.set(prefix+path,packed);index[prefix][sha(series(n))]={path};}
for(let n=1;n<=8;n++)publish('',n);publish('latino/',9);
const assets={fetch(r){const p=new URL(r.url).pathname.slice(1),m=/^(latino\/)?(.*)$/.exec(p),prefix=m[1]||'',rest=m[2];
 if(rest==='channel.json')return new Response(JSON.stringify({payload:JSON.stringify({schema:1,indexPath:'indexes/'+'a'.repeat(64)+'.bin'})}));
 if(rest==='indexes/'+'a'.repeat(64)+'.bin')return new Response(JSON.stringify({schema:1,series:index[prefix]}));
 if(files.has(p))return new Response(files.get(p));return new Response('nf',{status:404});}};
let cdata='';const ownerTk='o'.repeat(40);
const net=async(url,init)=>{const u=String(url);
 if(u.includes('zz_quota_ban'))return new Response(JSON.stringify({banned:!globalThis.exento}));
 if(u.includes('library_session_valid'))return new Response(globalThis.revoked?.has((init?.headers?.Authorization||'').slice(7))?'false':'true');
 if(u.includes('siteverify')){await env.QUOTA.get('global').fetch('https://quota/hmark?n='+cdata);return new Response(JSON.stringify({success:true,hostname:'zzanime.uk',action:'enlaces',cdata}));}
 if(u.includes('zz_editor_access'))return new Response(init?.headers?.Authorization==='Bearer '+ownerTk?'{"allowed":true,"aal2":true}':'{"allowed":false,"aal2":false}');
 return new Response(JSON.stringify({keys:[{...jwk,alg:'ES256',kid:'k1'}]}));};
const env={ASSETS:assets,REQUIRE_SESSION:'true',LINK_RULES:'enforce',QUOTA_MODE:'enforce',TURNSTILE_SECRET:'s',LINK_DOOR:'on',QUOTA:quota(),CLOUD_KEY:'cloud-secret-123'};
resetKeys();forgetBans();resetDoor();
const user=sub=>token({iss:ISS,role:'authenticated',aud:'authenticated',sub,exp:Math.floor(Date.now()/1000)+600});
const key=(n,c,v)=>sha('voe\0'+link(n,c,v));
const setting=async(o)=>{for(const [name,value] of Object.entries(o)){const r=await env.QUOTA.get('global').fetch('https://quota/admin/set?name='+name+'&value='+value);if(r.status!==200)throw Error('set '+name+' '+r.status);}};
const q=(o)=>'?'+new URLSearchParams(o).toString();
const call=(tk,path,{human=false,ip='203.0.113.7',env:e=env,auth}={})=>handle(new Request('https://respaldo.zzanime.uk'+path,{headers:{...(tk?{Authorization:'Bearer '+tk}:{}),...(auth?{Authorization:auth}:{}),'CF-Connecting-IP':ip,...(human?{'X-ZZ-Human':'tok-1234567890:q'+quizTarget(cdata)}:{})}}),e,net);
const one=(tk,n,c,v,opts)=>call(tk,'/enlace'+q({p:'',s:sha(series(n)),e:series(n)+c+'/',k:key(n,c,v)}),opts);
// A) a viewer whose first server fails tries the other two of the SAME chapter: never asked, even with lburst 2
{await setting({lburst:2,lgrace:0});const t=await user('espectador');
 for(const c of [1,2])for(const v of [0,1,2])assert.equal((await one(t,1,c,v)).status,200,'mismo capítulo '+c+'/'+v);
 // a third CHAPTER is new: 2 chapters in 10 minutes reached → asks
 assert.equal((await one(t,1,3,0)).status,428,'capítulo nuevo tras la ráfaga');
 // the stored chapter is the number of the chapter
 assert.deepEqual(db.prepare("select distinct ch from lseen where user='u:espectador' order by ch").all().map(r=>r.ch),['1','2']);}
// B) lchap: past that many servers of one chapter, a new one asks again
{env.QUOTA=quota();await setting({lburst:1,lchap:2,lgrace:0});const t=await user('lchap');
 assert.equal((await one(t,2,1,0)).status,200);assert.equal((await one(t,2,1,1)).status,200,'2.º del capítulo: libre');
 assert.equal((await one(t,2,1,2)).status,428,'3.º del capítulo con lchap 2: pide');}
// C) after passing the check once, the next lgrace new links (other chapters) open without asking; then it asks again
{env.QUOTA=quota();await setting({lburst:1,lgrace:2,lchap:0});const t=await user('gracia');
 assert.equal((await one(t,3,1,0)).status,200);
 let r=await one(t,3,2,0);assert.equal(r.status,428);cdata=(await r.json()).challenge;
 assert.equal((await one(t,3,2,0,{human:true})).status,200,'casilla pasada');
 assert.equal((await one(t,3,3,0)).status,200,'gracia 1');assert.equal((await one(t,3,4,0)).status,200,'gracia 2');
 assert.equal((await one(t,4,1,0)).status,428,'gracia agotada');}
// D) the daily cap still counts EVERY server (anti-copy): lcap 4 stops the 5th server even inside one chapter
{env.QUOTA=quota();await setting({lcap:4});const t=await user('tope');let codes=[];
 for(const c of [1,2])for(const v of [0,1,2])codes.push((await one(t,5,c,v)).status);
 assert.deepEqual(codes,[200,200,200,200,429,429],'tope diario por enlace');}
// E) one-time raise of strict owner values (24/11), only upward, not repeated
{const d=new DatabaseSync(':memory:');d.exec('create table settings(name text primary key,value integer not null,at integer not null)');
 for(const [n,v] of [['lsoft',30],['lburst',8],['lfull',2],['lcover',60],['lmin',6],['lipsoft',900]])d.prepare('insert into settings values(?,?,0)').run(n,v);
 const sql={exec(q,...b){const s=d.prepare(q);if(/^\s*select/i.test(q)){const r=s.all(...b);return {toArray:()=>r};}s.run(...b);return {toArray:()=>[]};}};
 new Quota({storage:{sql}});const got=Object.fromEntries(d.prepare('select name,value from settings').all().map(r=>[r.name,r.value]));
 assert.deepEqual(got,{lsoft:80,lburst:25,lfull:6,lcover:85,lmin:10,lipsoft:900});
 d.prepare("update settings set value=9 where name='lburst'").run();new Quota({storage:{sql}});
 assert.equal(d.prepare("select value from settings where name='lburst'").get().value,9,'no se repite');}
// F) 10/12 revisión: past the copy signal (nearly whole series), the same chapter and the grace do NOT relax anything
{env.QUOTA=quota();await setting({lfull:1,lmin:2,lcover:50,lgrace:10});const t=await user('copion');
 for(const c of [1,2])for(const v of [0,1,2])assert.equal((await one(t,6,c,v)).status,200,'preparación '+c+v);
 let r=await one(t,6,3,0);assert.equal(r.status,428,'serie casi entera: pide');cdata=(await r.json()).challenge;
 assert.equal((await one(t,6,3,0,{human:true})).status,200,'su casilla abre ese');
 assert.equal((await one(t,6,3,1)).status,428,'mismo capítulo: sigue pidiendo');
 assert.equal((await one(t,7,1,0)).status,428,'sin gracia para el copión');}
// G) many accounts behind one connection: the network signal also ignores the same chapter
{env.QUOTA=quota();await setting({lipsoft:3});const a=await user('red-a'),b=await user('red-b');
 for(const v of [0,1,2])assert.equal((await one(a,7,1,v,{ip:'192.0.2.90'})).status,200);
 assert.equal((await one(b,8,1,0,{ip:'192.0.2.90'})).status,428,'red llena');
 assert.equal((await one(a,7,1,0,{ip:'192.0.2.90'})).status,200,'reabrir sigue libre');}
// H) 10/12 bloqueo: lfast new chapters in one minute = a program: asks on every new link, no grace, no same chapter
{env.QUOTA=quota();await setting({lfast:3,lgrace:10});const t=await user('rapido');
 for(const c of [1,2,3])assert.equal((await one(t,1,c,0)).status,200,'capítulo '+c);
 let r=await one(t,1,4,0);assert.equal(r.status,428,'cuarto capítulo en un minuto');cdata=(await r.json()).challenge;
 assert.equal((await one(t,1,4,0,{human:true})).status,200);
 assert.equal((await one(t,1,4,1)).status,428,'mismo capítulo: también pide');assert.equal((await one(t,2,1,0)).status,428,'sin gracia');
 const lento=await user('normal');for(const c of [1,2])for(const v of [0,1,2])assert.equal((await one(lento,3,c,v)).status,200,'una persona normal');}
// I) 10/12 bloqueo: far past the daily cap and still asking → banned (account), like the legacy path; the owner/exempt never
{env.QUOTA=quota();await setting({lcap:2,lban:2});const t=await user('martillo'),codes=[];
 for(const c of [1,2,3,4])for(const v of [0,1])codes.push((await one(t,4,c,v)).status);
 assert.deepEqual(codes.slice(0,2),[200,200]);assert.ok(codes.slice(2).every(x=>x===429),codes.join());
 assert.equal(db.prepare("select kind from marks where key='u:martillo'").get()?.kind,'ban','expulsada');
 {const d=await user('con-aparato'),codesD=[];for(const c of [1,2,3,4])for(const v of [0,1])codesD.push((await handle(new Request('https://respaldo.zzanime.uk/enlace'+q({p:'',s:sha(series(6)),e:series(6)+c+'/',k:key(6,c,v)}),{headers:{Authorization:'Bearer '+d,'CF-Connecting-IP':'203.0.113.9','X-ZZ-Device':'f'.repeat(32)}}),env,net)).status);
  assert.equal(db.prepare("select kind from marks where key='u:con-aparato'").get()?.kind,'ban','cuenta expulsada: '+codesD);assert.equal(db.prepare("select count(*) c from marks where key like 'd:%'").get().c,0,'el aparato no se marca: solo la cuenta');}
 globalThis.exento=true;const o=await user('exenta'),oc=[];for(const c of [1,2,3])for(const v of [0,1])oc.push((await one(o,5,c,v)).status);globalThis.exento=false;
 assert.equal(db.prepare("select kind from marks where key='u:exenta'").get()?.kind,'exempt','la exenta no se expulsa');assert.equal(oc.at(-1),200);}
// J) lban 0: never banned, only refused (as before)
{env.QUOTA=quota();await setting({lcap:2,lban:0});const t=await user('sinban');for(const c of [1,2,3,4])for(const v of [0,1,2])await one(t,4,c,v);
 assert.equal(db.prepare("select count(*) c from marks").get().c,0,'nadie expulsado');}
console.log('test_mismo_capitulo ok');
