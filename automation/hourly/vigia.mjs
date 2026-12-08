// 09/12/2026: register of refused requests. It looks at an answer that has already been sent (it never changes or delays it)
// and, when it was a refusal, notes it: network (IPv6 cut to /64), country, browser, path WITHOUT parameters and, only when
// the session was genuine, the account. Never sessions, keys or what a person was watching.
import {netOf} from './quota.mjs';
const HEAVY=new Set(['falsa','nube','firma','dueno']),LIGHT=new Set(['sinsesion','humano','tope','rapido','tanteo']);
const ISSUER='https://zavtyglqhcfriqnnukqw.supabase.co/auth/v1';
const part=s=>JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'==='.slice((s.length+3)%4)),c=>c.charCodeAt(0))));
export function forged(auth,now=Date.now()){
 const m=/^Bearer ([^.\s]+)\.([^.\s]+)\.([^.\s]+)$/.exec(auth||'');if(!m)return false;
 try{part(m[1]);const c=part(m[2]);if(c.iss!==ISSUER)return true;return !(typeof c.exp==='number'&&c.exp*1000<now+120000);}catch{return true;}
}
/** What kind of refusal this answer was ('' = nothing to note). `copy` is a clone of the answer. */
export async function kindOf(request,copy,{user='',cloudBad=false,now=Date.now()}={}){
 if(request.method==='OPTIONS')return '';if(cloudBad)return 'nube';
 const s=copy.status;if(s===405)return 'tanteo';if(s===428)return 'humano';if(![401,403,429].includes(s))return '';
 let error='';try{error=String(JSON.parse((await copy.text()).slice(0,2000)).error||'');}catch{}
 if(s===429)return error==='daily_limit'?'tope':error==='slow_down'?'rapido':'';
 if(error==='device')return 'firma';const auth=request.headers.get('Authorization')||'';
 if(error==='owner')return user||!auth?'dueno':forged(auth,now)?'falsa':'';
 if(error==='login')return user?'':forged(auth,now)?'falsa':auth?'':'sinsesion';
 return '';
}
// A flood must not spend the free plan: repeated things are noted less and less often within the hour.
let hour=-1,seen=new Map(),spent={heavy:0,light:0};const BUDGET=200;
export function resetVigia(){hour=-1;}
function due(key,heavy,now=Date.now()){
 const h=Math.floor(now/3600000);if(h!==hour){hour=h;seen=new Map();spent={heavy:0,light:0};}
 const b=heavy?'heavy':'light';let x=seen.get(key);if(!x){if(spent[b]>=BUDGET||seen.size>=4000)return 0;x={n:0,sent:0,next:1};seen.set(key,x);}
 if(++x.n<x.next||spent[b]>=BUDGET)return 0;const d=x.n-x.sent;x.sent=x.n;x.next=x.n*5;spent[b]++;return d;
}
/** Notes one refusal. Never throws. */
export async function note(space,{kind,request,user='',server=''}){
 try{if(!space||!HEAVY.has(kind)&&!LIGHT.has(kind))return null;
  const h=request.headers,net=netOf(h.get('CF-Connecting-IP')||''),n=due([kind,net,user].join('|'),HEAVY.has(kind));if(!n)return null;
  const q=new URLSearchParams({k:kind,net,a:user,n:String(n),s:server,p:new URL(request.url).pathname.slice(0,120),ua:(h.get('User-Agent')||'').slice(0,160),c:String(request.cf?.country||'').slice(0,2),as:String(request.cf?.asOrganization||'').slice(0,60)});
  await space.get(space.idFromName('vigia')).fetch('https://quota.local/vigia/note?'+q);}catch{}
 return null;
}
