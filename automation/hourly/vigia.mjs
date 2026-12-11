// 09/12/2026: register of refused requests. It looks at an answer that has already been sent (it never changes or delays it)
// and, when it was a refusal, notes it: network (IPv6 cut to /64), country, browser, path WITHOUT parameters and, only when
// the session was genuine, the account. Never sessions, keys or what a person was watching.
import {netOf} from './quota.mjs';
const HEAVY=new Set(['falsa','nube','firma','dueno']),LIGHT=new Set(['sinsesion','humano','tope','rapido','tanteo']);
// 11/12/2026: for these kinds (never for someone who just met the human check or a limit) the facts of the request are kept too.
const DETAILED=new Set([...HEAVY,'tanteo']);
/** What sent the request: 'app', 'robot', 'programa', 'finge' (says it is a browser but does not behave like one) or 'navegador'. */
export function programKind(h){const ua=h.get('User-Agent')||'';
 if(h.get('X-ZZ-Device'))return 'app';if(/headless|phantom|selenium|puppeteer|playwright/i.test(ua)||/bot\b|crawler|spider|scanner|nikto|sqlmap|nuclei|zgrab|masscan|censys/i.test(ua))return 'robot';
 if(!/^Mozilla\/5\.0 .*(?:Chrome|Firefox|Safari)\//.test(ua))return 'programa';
 return !h.get('Sec-Fetch-Site')&&!h.get('Accept-Language')?'finge':'navegador';}
/** 'otra' = sent by another web page (a planted link or picture: this person may be a victim), 'nuestra' = from our own pages, 'directa' = typed or scripted. */
export function way(h){const s=h.get('Sec-Fetch-Site')||'',from=h.get('Referer')||h.get('Origin')||'';if(s==='cross-site')return 'otra';if(s==='same-origin'||s==='same-site')return 'nuestra';
 if(s==='none'||!from)return 'directa';try{return /(?:^|\.)zzanime\.uk$/.test(new URL(from).hostname)?'nuestra':'otra';}catch{return 'otra';}}
/** Extra facts of one refusal, all from the request itself: nothing is asked of, or left in, the visitor's browser. */
export function detail(request){const h=request.headers,cf=request.cf||{},t=(v,m)=>String(v??'').replace(/[\u0000-\u001f\u007f]/g,' ').slice(0,m);
 let ref='';try{const host=new URL(h.get('Referer')||h.get('Origin')||'').hostname;if(!/(?:^|\.)zzanime\.uk$/.test(host))ref=host;}catch{}
 return {m:t(request.method,8),ci:t(cf.city,50),rg:t(cf.region,50),tz:t(cf.timezone,40),an:/^[0-9]{1,10}$/.test(String(cf.asn??''))?String(cf.asn):'',rf:t(ref,80),
  la:t((h.get('Accept-Language')||'').split(',').slice(0,3).map(x=>x.split(';')[0].trim()).join(', '),40),sg:t([cf.httpProtocol,cf.tlsVersion,String(cf.tlsClientCiphersSha1||'').slice(0,12)].filter(Boolean).join(' · '),60),br:programKind(h),w:way(h),ip:t(h.get('CF-Connecting-IP'),45),ry:t(h.get('CF-Ray'),40)};}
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
const SITE=40,siteKey=net=>net.includes(':')?net.split(':').slice(0,3).join(':'):net.split('.').slice(0,3).join('.');
let sites=new Map();
let hour=-1,seen=new Map(),spent={heavy:0,light:0,step:0};const BUDGET=200,STEPS=60,PATHS=8;
export function resetVigia(){hour=-1;}
function due(key,heavy,now=Date.now(),path='',net=''){
 const h=Math.floor(now/3600000);if(h!==hour){hour=h;sites=new Map();seen=new Map();spent={heavy:0,light:0,step:0};}
 const b=heavy?'heavy':'light';let x=seen.get(key);if(!x){if(spent[b]>=BUDGET||seen.size>=4000)return 0;if(net){const k=b+siteKey(net),c=sites.get(k)||0;if(c>=SITE)return 0;sites.set(k,c+1);}x={n:0,sent:0,next:1,paths:new Set()};seen.set(key,x);}
 const step=path&&!x.paths.has(path)&&x.paths.size<PATHS;if(step)x.paths.add(path);
 if(++x.n<x.next||spent[b]>=BUDGET){if(!step||x.n===1||spent.step>=STEPS)return 0;spent.step++;const d=x.n-x.sent;x.sent=x.n;return d;}
 const d=x.n-x.sent;x.sent=x.n;x.next=x.n*5;spent[b]++;return d;
}
/** Notes one refusal. Never throws. */
export async function note(space,{kind,request,user='',server=''}){
 try{if(!space||!HEAVY.has(kind)&&!LIGHT.has(kind))return null;
  const h=request.headers,net=netOf(h.get('CF-Connecting-IP')||''),path=new URL(request.url).pathname.slice(0,120),full=DETAILED.has(kind),n=due([kind,net,user].join('|'),HEAVY.has(kind),Date.now(),full?path:'',net);if(!n)return null;
  const q=new URLSearchParams({k:kind,net,a:user,n:String(n),s:server,p:path,ua:(h.get('User-Agent')||'').slice(0,160),c:String(request.cf?.country||'').slice(0,2),as:String(request.cf?.asOrganization||'').slice(0,60),...(full?{dt:'1',...detail(request)}:{})});
  await space.get(space.idFromName('vigia')).fetch('https://quota.local/vigia/note?'+q);}catch{}
 return null;
}
