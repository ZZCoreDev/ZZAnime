import assert from 'node:assert/strict';
import {createHash,generateKeyPairSync,sign} from 'node:crypto';
import {checkWeb,checkApp,surely,openManifest,APP_LIST,APPS,WEB,CERT} from './guardian.mjs';
const sha=x=>createHash('sha256').update(x).digest('hex'),k=generateKeyPairSync('ed25519'),other=generateKeyPairSync('ed25519'),pem=k.publicKey.export({type:'spki',format:'pem'});
const pages={'/':'inicio','/ver/':'ver','/ver/ver.js':'codigo'};for(let i=0;i<9;i++)pages['/x'+i+'.css']='x'+i;const CSP="default-src 'none'";
const make=(priv=k.privateKey)=>{const payload=JSON.stringify({schema:1,at:'x',files:Object.fromEntries(Object.entries(pages).map(([p,t])=>[p,sha(t)])),csp:{'/':sha(CSP)}});return JSON.stringify({schema:1,payload,sig:sign(null,Buffer.from(payload),priv).toString('base64')});};
const site=(change={},o={})=>async url=>{const p=new URL(url).pathname;if(p==='/integridad.json')return new Response(o.manifest??make(),{status:o.mstatus||200});
 const body=change[p]??pages[p];if(body instanceof Error)throw body;if(typeof body==='number')return new Response('',{status:body});return new Response(body??'',{status:body===undefined?404:200,headers:{'content-security-policy':o.csp??CSP}});};
assert.deepEqual(await checkWeb(site(),pem),[]);
assert.deepEqual(await checkWeb(site({'/ver/ver.js':'malo'}),pem),['web']);
assert.deepEqual(await checkWeb(site({'/ver/ver.js':404}),pem),['web']);
assert.deepEqual(await checkWeb(site({'/':302}),pem),['web','cabeceras']);
assert.deepEqual(await checkWeb(site({},{csp:"default-src *"}),pem),['cabeceras']);
assert.deepEqual(await checkWeb(site({'/x1.css':503}),pem),['web-lectura']);
assert.deepEqual(await checkWeb(site({'/x1.css':Error('red')}),pem),['web-lectura']);
for(const manifest of [make(other.privateKey),'{}','no es json','{"schema":1,"payload":"{}","sig":""}'])assert.deepEqual(await checkWeb(site({},{manifest}),pem),['web-firma']);
assert.deepEqual(await checkWeb(site({},{mstatus:404}),pem),['web-firma']);assert.deepEqual(await checkWeb(site({},{mstatus:503}),pem),['web-lectura']);
assert.deepEqual(await checkWeb(async()=>{throw Error('x');},pem),['web-lectura']);
{const x=JSON.parse(make());x.payload=x.payload.replace(sha('codigo'),sha('malo'));assert.equal(openManifest(JSON.stringify(x),pem),null);}
const apk=Buffer.from('apk de verdad'),a=APP_LIST[0],good={packageName:a.name,apkUrl:APPS+a.apk,sha256:sha(apk),bytes:apk.length},ours=()=>'Signer #1 certificate SHA-256 digest: '+CERT+'\n';
const hub=(m=good,file=apk,status=200)=>async url=>new Response(url.endsWith('.json')?(typeof m==='string'?m:JSON.stringify(m)):file,{status});
assert.equal(await checkApp(hub(),a,ours),true);assert.equal(await checkApp(hub({...good,apkUrl:'https://malo/x.apk'}),a,ours),false);assert.equal(await checkApp(hub({...good,brandedApkUrl:'https://malo/x.apk'}),a,ours),false);
assert.equal(await checkApp(hub(good,Buffer.from('otra')),a,ours),false);assert.equal(await checkApp(hub('roto'),a,ours),false);assert.equal(await checkApp(hub(good,apk,404),a,ours),null);
assert.equal(await checkApp(hub(),a,()=>'Signer #1 certificate SHA-256 digest: '+'a'.repeat(64)),false);assert.equal(await checkApp(hub(),a,()=>ours()+'Signer #2 certificate SHA-256 digest: '+'b'.repeat(64)),false);
assert.equal(await checkApp(hub(),a,()=>''),false);assert.equal(await checkApp(hub(),a,()=>{throw Error('sin firma');}),false);
{let n=0;assert.deepEqual(await surely(async()=>n++?[]:['web'],async()=>{}),[]);assert.deepEqual(await surely(async()=>['web'],async()=>{}),['web']);}
console.log('guardian: correcto');
