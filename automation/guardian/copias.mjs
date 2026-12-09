// 10/12/2026 (Robin): buscador de copias. Busca dominios con un nombre parecido a ZZAnime que existan, y certificados
// recientes con «zzanime» en el nombre que no sean nuestros. Solo lee datos públicos (DNS y crt.sh). Nunca falla: si algo
// no responde, devuelve lo que sí ha podido mirar. El editor recuerda lo ya visto y solo avisa de lo nuevo.
import {promises as dnsp} from 'node:dns';
const dns=new dnsp.Resolver({timeout:2500,tries:2});
const NAMES=['zzanime','zz-anime','zzanimes','zzanimetv','zzanime-tv','zzanimeapp','zzanime-app','zzanimeoficial','zzannime','zzanimme','zzamine'];
const TLDS=['com','net','org','es','uk','co.uk','app','tv','io','co','xyz','site','online','to','me','info','top','pro','lat','club','live','cc','vip','fun','mx','ar','cl','pe'];
const OURS=/(^|\.)zzanime\.uk$|\.zzcoredev\.workers\.dev$/;
export const DOMAIN=/^(?=.{4,60}$)[a-z0-9-]{1,40}(\.[a-z0-9-]{1,20}){1,3}$/;
export const candidates=()=>NAMES.flatMap(n=>TLDS.map(t=>n+'.'+t)).filter(d=>!OURS.test(d));
async function exists(name,resolver){for(const f of ['resolveNs','resolve4']){try{const r=await resolver[f](name);if(r&&r.length)return true;}catch{}}return false;}
export async function lookNames(resolver=dns,list=candidates(),until=Date.now()+240000){const found=[];
 for(let i=0;i<list.length&&Date.now()<until;i+=8){const part=list.slice(i,i+8);const ok=await Promise.all(part.map(d=>exists(d,resolver)));part.forEach((d,j)=>{if(ok[j])found.push(d);});}
 return found;}
export async function lookCerts(fetcher,now=Date.now()){try{
 const r=await fetcher('https://crt.sh/?q=%25zzanime%25&output=json&exclude=expired',{headers:{'User-Agent':'ZZAnime-nube (guardian)'},signal:AbortSignal.timeout(60000)});
 if(!r.ok)return [];const list=await r.json();if(!Array.isArray(list))return [];const out=new Set();
 for(const c of list){const t=Date.parse(c?.not_before||'');if(!(t>now-14*86400000))continue;
  for(let n of String(c?.name_value||'').toLowerCase().split('\n')){n=n.replace(/^\*\./,'').trim();if(DOMAIN.test(n)&&!OURS.test(n))out.add(n);}}
 return [...out];}catch{return [];}}
/** Como mucho 10 nombres, ordenados, sin repetir. */
export async function lookCopies(fetcher,resolver=dns){const all=[...new Set([...(await lookNames(resolver)),...(await lookCerts(fetcher))])].filter(d=>DOMAIN.test(d)).sort();return all.slice(0,10);}
