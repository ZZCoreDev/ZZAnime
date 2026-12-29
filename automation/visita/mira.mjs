// Después de publicar la web (Robin, 29/12/2026): el visitante de prueba la recorre. Si una versión que nunca ha pasado la visita
// falla dos veces, vuelve la última que sí la pasó y se avisa. Si la que falla ya la había pasado, o la anterior falla igual, la
// causa está fuera de la versión: no se cambia nada y solo se avisa. ZZ_VISITA=avisar: solo avisa. El editor tiene delante la puerta
// de Cloudflare y no se visita desde fuera: se visita justo antes de publicarlo (su prueba tests/visita.test.mjs).
import {readFileSync,writeFileSync,existsSync} from 'node:fs';
export const SCRIPT='zzanime-web',DAY=864e5;
const API='https://api.cloudflare.com/client/v4/accounts/';
export function cloudflare(account,token,fetcher=fetch,script=SCRIPT){const url=API+account+'/workers/scripts/'+script+'/deployments',call=async(body)=>{const r=await fetcher(url,{method:body?'POST':'GET',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{}),signal:AbortSignal.timeout(30000)});const j=await r.json().catch(()=>null);if(!r.ok||!j?.success)throw Error('cloudflare '+r.status);return j.result;};
 return {/** Version at 100 % now, '' when it is shared or unknown. */async live(){const d=((await call())?.deployments||[]).slice().sort((a,b)=>String(b.created_on).localeCompare(String(a.created_on)))[0],v=d?.versions||[];return v.length===1&&v[0].percentage===100?String(v[0].version_id):'';},
  async put(id,why='Visitante de prueba: vuelta a la versión que funciona'){await call({strategy:'percentage',versions:[{percentage:100,version_id:id}],annotations:{'workers/message':why}});},
  /** 30/12: the last versions that have been on the web, newest first, each with the day it was put there for the first time. */
  async list(){const first=new Map();for(const d of (await call())?.deployments||[]){const v=d?.versions?.length===1&&d.versions[0].percentage===100?String(d.versions[0].version_id):'',at=Date.parse(d.created_on);if(ID.test(v)&&at>0)first.set(v,Math.min(at,first.get(v)??Infinity));}
   return [...first].map(([v,at])=>({v,at})).sort((x,y)=>y.at-x.at);}};}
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
/** 30/12: how long Inicio takes, kept with its version (the last fifteen days). Robin sees it in the editor; it decides nothing here. */
export function remember(memory,before,ms,now=Date.now()){const old=(Array.isArray(before?.speed)?before.speed:[]).filter(x=>Number.isSafeInteger(x?.at)&&now-x.at<15*DAY&&x.at<=now&&x.ms>0&&ID.test(x.v||''));return {...memory,...(before?.drill?{drill:before.drill}:{}),...(before?.web?{web:before.web}:{}),...(before?.back?{back:before.back}:{}),speed:[...old,...(ms>0&&ID.test(memory.good||'')?[{at:now,ms,v:memory.good}]:[])].slice(-130)};}
/** 30/12 (Robin): the versions the editor offers to go back to: the last six of the last month, and whether each one has passed a visit. */
export function shelf(list,live,memory,before,now=Date.now()){const ok=new Set([memory?.good,...(memory?.speed||[]).map(x=>x.v),...(before?.web?.list||[]).filter(x=>x?.ok).map(x=>x.v)]);
 return {now:live,list:list.filter(x=>x.v===live||now-x.at<30*DAY).slice(0,6).map(x=>({...x,...(ok.has(x.v)?{ok:true}:{})}))};}
const MARK='<!-- visita:web -->',LABEL='vigia',DRILLED='<!-- visita:ensayo -->';
/** One open issue at most: opened, commented only when the text changes, closed when all is well. */
export async function tell(gh,notice,now=new Date(),[MARKED,title,well]=[MARK,'La web no pasa la visita de prueba','La web vuelve a pasar la visita']){if(notice===null)return 'none';const rows=await gh('GET','/issues?state=open&labels='+LABEL+'&per_page=100'),i=rows.find(x=>(x.body||'').includes(MARKED)),body=MARKED+'\n'+notice+'\n\nVisitante automático, con una cuenta y datos inventados.';
 if(!notice){if(!i)return 'none';await gh('POST','/issues/'+i.number+'/comments',{body:well+' ('+now.toISOString().slice(0,16).replace('T',' ')+' UTC).'});await gh('PATCH','/issues/'+i.number,{state:'closed'});return 'closed';}
 if(!i){await gh('POST','/issues',{title:'[Vigía] '+title,body,labels:[LABEL]});return 'open';}
 if(i.body===body)return 'same';await gh('PATCH','/issues/'+i.number,{body});await gh('POST','/issues/'+i.number+'/comments',{body:notice});return 'updated';}
// In a function, never awaited at the top of the file: ensayo.mjs imports this one, and each would wait for the other for ever.
async function main(){const file=process.argv[3],{createRequire}=await import('node:module'),{VISITS,ORIGINS,speed,median}=await import('./visita.mjs'),{ORIGIN:DRILL_ORIGIN,due,drillFor}=await import('./ensayo.mjs'),{chromium}=createRequire(process.env.PLAYWRIGHT_DIR+'/x.js')('playwright-core');
 const using=async f=>{const b=await chromium.launch({executablePath:process.env.CHROME_PATH||'/usr/bin/google-chrome',headless:true});try{return await f(b);}finally{await b.close().catch(()=>{});}},visit=()=>using(b=>VISITS.web(b,ORIGINS.web));
 let memory={};try{if(existsSync(file))memory=JSON.parse(readFileSync(file,'utf8'));}catch{}
 const gh=async(method,path,body)=>{const r=await fetch('https://api.github.com/repos/'+process.env.GITHUB_REPOSITORY+path,{method,headers:{Authorization:'Bearer '+process.env.GH_TOKEN,Accept:'application/vnd.github+json','User-Agent':'ZZAnime-visita'},...(body?{body:JSON.stringify(body)}:{})});if(!r.ok)throw Error('GitHub '+r.status);return r.json();};
 const cf=cloudflare(process.env.CLOUDFLARE_ACCOUNT_ID,process.env.CLOUDFLARE_API_TOKEN);
 // Robin asked from the editor for an older version: that, and nothing else.
 if(process.env.ZZ_VOLVER){const {goBack}=await import('./volver.mjs'),kept=await goBack({cf,visit,memory,to:process.env.ZZ_VOLVER});writeFileSync(file,JSON.stringify(kept));console.log('vuelta pedida:',kept.back.text);return;}
 const x=await round({cf,visit,memory,only:process.env.ZZ_VISITA==='avisar'});
 const ms=x.notice===''?await using(async b=>{const l=[];for(let i=0;i<6;i++)l.push(await speed(b,ORIGINS.web));return median(l.slice(1));}).catch(()=>0):0;if(ms)console.log('Inicio en',ms,'ms (móvil lento)');
 const kept=remember(x.memory,memory,ms);try{kept.web=shelf(await cf.list(),await cf.live(),kept,memory);}catch{}writeFileSync(file,JSON.stringify(kept));
 // Once a month, and only with the real web in good health: the rehearsal in the test web.
 if(x.notice===''&&(process.env.ZZ_ENSAYO==='si'||due(kept.drill))){const d=await drillFor(process.env.CLOUDFLARE_ACCOUNT_ID,process.env.CLOUDFLARE_API_TOKEN,()=>using(b=>VISITS.web(b,DRILL_ORIGIN)));kept.drill={at:Date.now(),...d};
  console.log('ensayo:',d.ok===null?'no se pudo hacer ('+d.why+')':d.ok?'la vuelta atrás funciona':'FALLA: '+d.why);
  if(d.ok!==null)console.log('aviso del ensayo:',await tell(gh,d.ok?'':'El ensayo mensual ha fallado: '+d.why+'. Tu web no está afectada, pero si una versión saliera rota puede que no volviera sola a la anterior.',new Date(),[DRILLED,'La vuelta atrás automática falla en el ensayo','El ensayo vuelve a salir bien']));}
 writeFileSync(file,JSON.stringify(kept));console.log(x.notice===null?'No se ha podido mirar; otra vez será.':x.notice||'La web pasa la visita.');console.log('aviso:',await tell(gh,x.notice));}
if(process.argv[2]==='web')main().catch(e=>{console.error('visita:',String(e?.message||e).slice(0,200));process.exit(1);});
