// Guardián: comprueba cada hora que la web y las apps que se descargan son las nuestras y se lo cuenta al editor.
// Aquí no se publica ningún detalle: el registro solo dice si la revisión terminó.
import {createHash,createPublicKey,verify} from 'node:crypto';
import {readFileSync,writeFileSync,mkdtempSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {lookCopies} from './copias.mjs';
export const WEB='https://zzanime.uk',APPS='https://github.com/ZZCoreDev/ZZAnime/releases/download/v1.0/',EDITOR='https://zzanime-editor.zzcoredev.workers.dev';
export const CERT='71eabff504d6da93e1ab47ff83b6cc38bb002cdad6bc8a0ab93bc6fbbe40fd72';
const sha=x=>createHash('sha256').update(x).digest('hex'),AGENT='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36';
export function openManifest(text,pem){try{const x=JSON.parse(text);if(x.schema!==1||typeof x.payload!=='string'||!verify(null,Buffer.from(x.payload),createPublicKey(pem),Buffer.from(x.sig,'base64')))return null;
 const p=JSON.parse(x.payload);return p.schema===1&&p.files&&Object.keys(p.files).length>=10&&p.files['/']&&p.files['/ver/']&&p.files['/ver/ver.js']&&p.csp?.['/']?p:null;}catch{return null;}}
async function read(fetcher,path){const r=await fetcher(WEB+path+(path.includes('?')?'&':'?')+'zzg='+Math.random().toString(36).slice(2),{headers:{'User-Agent':AGENT,'Cache-Control':'no-cache'},redirect:'manual',signal:AbortSignal.timeout(20000)});
 const body=Buffer.from(await r.arrayBuffer());return {status:r.status,body,csp:r.headers.get('content-security-policy')||''};}
/** Web: [] or the problems seen. */
export async function checkWeb(fetcher,pem){
 let m;try{m=await read(fetcher,'/integridad.json');}catch{return ['web-lectura'];}
 if(m.status>=500||m.status===403||m.status===429)return ['web-lectura'];
 const p=m.status===200?openManifest(m.body.toString('utf8'),pem):null;if(!p)return ['web-firma'];
 const out=new Set();let unread=0;
 for(const [path,hash] of Object.entries(p.files)){let x=null;try{x=await read(fetcher,path);}catch{}
  if(!x||x.status>=500||x.status===403||x.status===429){unread++;continue;}
  if(x.status!==200||sha(x.body)!==hash)out.add('web');if(p.csp[path]&&sha(x.csp)!==p.csp[path])out.add('cabeceras');}
 if(unread)out.add('web-lectura');return [...out];}
/** One app: true = ours, false = not ours, null = could not be read. `certs(file)` = what apksigner prints. */
export async function checkApp(fetcher,{apk,json,name},certs){try{
 const get=async f=>{const r=await fetcher(APPS+f,{headers:{'User-Agent':'ZZAnime-nube (guardian)'},signal:AbortSignal.timeout(120000)});if(r.status!==200)throw Error('read');return Buffer.from(await r.arrayBuffer());};
 let m;const raw=await get(json);try{m=JSON.parse(raw.toString('utf8'));}catch{return false;}const file=await get(apk);
 if(m.packageName!==name||m.apkUrl!==APPS+apk||m.brandedApkUrl&&m.brandedApkUrl!==APPS+apk||m.sha256!==sha(file)||m.bytes!==file.length)return false;
 let text;try{text=certs(file);}catch{return false;}
 const all=[...text.matchAll(/certificate SHA-256 digest:\s*([0-9a-f]{64})/gi)].map(x=>x[1].toLowerCase());return all.length>0&&all.every(x=>x===CERT);
}catch{return null;}}
export const APP_LIST=[{code:'app-movil',apk:'ZZAnimeMobile.apk',json:'update-mobile.json',name:'tv.jkanime.mobile'},{code:'app-tv',apk:'ZZAnimeTV.apk',json:'update.json',name:'tv.jkanime.web'}];
export async function look(fetcher,pem,certs,apps=APP_LIST){const out=await checkWeb(fetcher,pem);for(const a of apps)if(await checkApp(fetcher,a,certs)===false)out.push(a.code);return out;}
/** Looks again before believing it: during a publication files change under our feet. Only what is seen every time counts. */
export async function surely(once,wait,tries=3){let seen=await once();for(let i=1;i<tries&&seen.length;i++){await wait();const again=await once();seen=seen.filter(x=>again.includes(x));}return seen;}
async function main(){
 const pem=readFileSync(new URL('./web-public.pem',import.meta.url),'utf8'),dir=mkdtempSync(join(tmpdir(),'zz-')),signer=process.env.APKSIGNER;
 const certs=file=>{const f=join(dir,'app.apk');writeFileSync(f,file);return execFileSync(signer,['verify','--print-certs',f],{encoding:'utf8',timeout:120000,stdio:['ignore','pipe','ignore']});};
 execFileSync(signer,['--version'],{stdio:'ignore'}); // without the tool nothing can be said about the apps: stop here
 const problems=await surely(()=>look(fetch,pem,certs),()=>new Promise(r=>setTimeout(r,90000)));
 const copias=await lookCopies(fetch); // 10/12: webs con nombre parecido (el editor solo avisa de las nuevas)
 const key=process.env.ZZ_EDITOR_CLOUD_KEY||'';const r=await fetch(EDITOR+'/api/cloud/guardian',{method:'POST',headers:{'Content-Type':'application/json','User-Agent':'ZZAnime-nube (guardian)','X-ZZ-Cloud':key},body:JSON.stringify({schema:1,problems,copias}),redirect:'error',signal:AbortSignal.timeout(20000)});
 if(r.status!==200)throw Error('el editor no ha recogido el informe ('+r.status+')');console.log('Revisión terminada y entregada.');
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(e=>{console.error('Revisión sin terminar: '+e.message);process.exit(1);});
