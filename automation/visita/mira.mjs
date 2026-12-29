// Después de publicar la web (Robin, 29/12/2026): el visitante de prueba la recorre. Si una versión que nunca ha pasado la visita
// falla dos veces, vuelve la última que sí la pasó y se avisa. Si la que falla ya la había pasado, o la anterior falla igual, la
// causa está fuera de la versión: no se cambia nada y solo se avisa. ZZ_VISITA=avisar: solo avisa. El editor tiene delante la puerta
// de Cloudflare y no se visita desde fuera: se visita justo antes de publicarlo (su prueba tests/visita.test.mjs).
import {readFileSync,writeFileSync,existsSync} from 'node:fs';
export const SCRIPT='zzanime-web',DAY=864e5;
const API='https://api.cloudflare.com/client/v4/accounts/';
export function cloudflare(account,token,fetcher=fetch){const url=API+account+'/workers/scripts/'+SCRIPT+'/deployments',call=async(body)=>{const r=await fetcher(url,{method:body?'POST':'GET',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{}),signal:AbortSignal.timeout(30000)});const j=await r.json().catch(()=>null);if(!r.ok||!j?.success)throw Error('cloudflare '+r.status);return j.result;};
 return {/** Version at 100 % now, '' when it is shared or unknown. */async live(){const d=((await call())?.deployments||[]).slice().sort((a,b)=>String(b.created_on).localeCompare(String(a.created_on)))[0],v=d?.versions||[];return v.length===1&&v[0].percentage===100?String(v[0].version_id):'';},
  async put(id){await call({strategy:'percentage',versions:[{percentage:100,version_id:id}],annotations:{'workers/message':'Visitante de prueba: vuelta a la versión que funciona'}});}};}
const ID=/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
/** One round. Returns {memory, notice}: notice = null (nothing to say), '' (all well: close it) or the text of the warning. */
export async function round({cf,visit,memory={},only=false,now=Date.now(),wait=ms=>new Promise(r=>setTimeout(r,ms))}){
 const good=ID.test(memory.good||'')?memory.good:'',seen=async()=>{const bad=await visit();return bad.includes('lectura')?null:bad;},twice=async()=>{let b=await seen();if(b&&!b.length)return b;await wait(60000);return seen();},live=async()=>{try{return await cf.live();}catch{return '';}};
 const cur=await live(),bad=await twice();
 if(!bad)return {memory,notice:memory.at&&now-memory.at>2*DAY?'Hace más de dos días que el visitante no consigue abrir la web desde la nube, así que no puede comprobarla.':null};
 if(!bad.length)return {memory:{good:cur&&await live()===cur?cur:good,at:now},notice:''};
 const what='No pasa la visita: '+bad.join('; ')+'.';
 if(!cur||!good)return {memory,notice:what+' No he cambiado nada: no sé cuál es la última versión que funcionaba.'};
 if(cur===good)return {memory,notice:what+' Esta misma versión sí funcionaba antes, así que la causa está fuera de ella y no he cambiado nada.'};
 if(only)return {memory,notice:what+' No he cambiado nada: la vuelta atrás está apagada.'};
 if(await live()!==cur)return {memory,notice:null}; // se acaba de publicar otra: la mira la próxima vuelta
 try{await cf.put(good);}catch{return {memory,notice:what+' He intentado volver a la versión anterior y Cloudflare no me ha dejado.'};}
 await wait(30000);const old=await twice();
 if(old&&!old.length)return {memory:{good,at:now},notice:what+' **He vuelto a poner la versión anterior, que funciona.** La nueva hay que arreglarla y publicarla otra vez.'};
 if(await live()===good)try{await cf.put(cur);}catch{return {memory,notice:what+' Tampoco funciona la anterior, que es la que ha quedado puesta.'};}
 return {memory,notice:what+' La versión anterior falla igual, así que la causa está fuera: he dejado puesta la nueva.'};}
const MARK='<!-- visita:web -->',LABEL='vigia';
/** One open issue at most: opened, commented only when the text changes, closed when all is well. */
export async function tell(gh,notice,now=new Date()){if(notice===null)return 'none';const rows=await gh('GET','/issues?state=open&labels='+LABEL+'&per_page=100'),i=rows.find(x=>(x.body||'').includes(MARK)),body=MARK+'\n'+notice+'\n\nVisitante automático, con una cuenta y datos inventados.';
 if(!notice){if(!i)return 'none';await gh('POST','/issues/'+i.number+'/comments',{body:'La web vuelve a pasar la visita ('+now.toISOString().slice(0,16).replace('T',' ')+' UTC).'});await gh('PATCH','/issues/'+i.number,{state:'closed'});return 'closed';}
 if(!i){await gh('POST','/issues',{title:'[Vigía] La web no pasa la visita de prueba',body,labels:[LABEL]});return 'open';}
 if(i.body===body)return 'same';await gh('PATCH','/issues/'+i.number,{body});await gh('POST','/issues/'+i.number+'/comments',{body:notice});return 'updated';}
if(process.argv[2]==='web'){const file=process.argv[3],{createRequire}=await import('node:module'),{VISITS,ORIGINS}=await import('./visita.mjs'),{chromium}=createRequire(process.env.PLAYWRIGHT_DIR+'/x.js')('playwright-core');
 const visit=async()=>{const b=await chromium.launch({executablePath:process.env.CHROME_PATH||'/usr/bin/google-chrome',headless:true});try{return await VISITS.web(b,ORIGINS.web);}finally{await b.close().catch(()=>{});}};
 let memory={};try{if(existsSync(file))memory=JSON.parse(readFileSync(file,'utf8'));}catch{}
 const gh=async(method,path,body)=>{const r=await fetch('https://api.github.com/repos/'+process.env.GITHUB_REPOSITORY+path,{method,headers:{Authorization:'Bearer '+process.env.GH_TOKEN,Accept:'application/vnd.github+json','User-Agent':'ZZAnime-visita'},...(body?{body:JSON.stringify(body)}:{})});if(!r.ok)throw Error('GitHub '+r.status);return r.json();};
 const x=await round({cf:cloudflare(process.env.CLOUDFLARE_ACCOUNT_ID,process.env.CLOUDFLARE_API_TOKEN),visit,memory,only:process.env.ZZ_VISITA==='avisar'});
 writeFileSync(file,JSON.stringify(x.memory));console.log(x.notice===null?'No se ha podido mirar; otra vez será.':x.notice||'La web pasa la visita.');console.log('aviso:',await tell(gh,x.notice));}
