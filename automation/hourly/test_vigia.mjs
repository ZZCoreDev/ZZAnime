// 09/12/2026: the channel writes suspicious refusals down without changing or delaying any answer.
import assert from 'node:assert/strict';
import {watched,handle,resetKeys} from './channel_gate.mjs';
import {resetVigia,kindOf} from './vigia.mjs';
const notes=[],env={REQUIRE_SESSION:'true',CLOUD_KEY:'k'.repeat(40),ASSETS:{fetch:async()=>new Response('x')},VIGIA:{idFromName:n=>n,get:n=>({fetch:async u=>{notes.push([n,Object.fromEntries(new URL(u).searchParams)]);return Response.json({ok:true});}})}};
const fetcher=async()=>new Response('{"keys":[]}');
async function go(path,headers={},e=env){const jobs=[],req=()=>new Request('https://respaldo.zzanime.uk'+path,{headers:{'CF-Connecting-IP':'81.34.5.6',...headers}}),r=await watched(req(),e,{waitUntil:j=>jobs.push(j)},fetcher);await Promise.all(jobs);const plain=await handle(req(),e,fetcher);assert.equal(r.status,plain.status);assert.equal(await r.text(),await plain.text());return r;}
resetKeys();resetVigia();
assert.equal((await go('/enlace?p=&s=1')).status,401);assert.equal(notes.length,1);assert.equal(notes[0][0],'vigia');assert.equal(notes[0][1].k,'sinsesion');assert.equal(notes[0][1].p,'/enlace','no parameters');assert.equal(notes[0][1].s,'enlaces');
await go('/channel.json',{'X-ZZ-Cloud':'mala'});assert.equal(notes.at(-1)[1].k,'nube');
assert.equal(notes.at(-1)[1].dt,'1');assert.equal(notes.at(-1)[1].br,'programa');assert.equal(notes[0][1].dt,undefined,'a visitor without a session gets no detail');
let n=notes.length;await go('/channel.json',{'X-ZZ-Cloud':env.CLOUD_KEY});await go('/channel.json');assert.equal(notes.length,n,'normal use is never written down');
const claims=Buffer.from(JSON.stringify({iss:'https://otro',exp:9e9})).toString('base64url');resetVigia();await go('/opciones',{Authorization:'Bearer '+Buffer.from('{"alg":"ES256","kid":"z"}').toString('base64url')+'.'+claims+'.AAAA'});assert.equal(notes.at(-1)[1].k,'falsa');assert.equal(notes.at(-1)[1].a,'');
n=notes.length;resetVigia();const {VIGIA,...bare}=env;assert.equal((await go('/enlace',{},bare)).status,401);assert.equal(notes.length,n);
const broken={...env,VIGIA:{idFromName(){throw Error('down');}}};assert.equal((await go('/enlace',{},broken)).status,401);
const req=new Request('https://respaldo.zzanime.uk/enlace');for(const [s,e,k] of [[428,'human','humano'],[429,'daily_limit','tope'],[429,'slow_down','rapido'],[401,'device','firma'],[403,'owner','dueno'],[426,'update_app',''],[503,'unavailable','']])assert.equal(await kindOf(req,new Response(JSON.stringify({error:e}),{status:s})),k,e);
console.log('vigia del canal: correcto');
