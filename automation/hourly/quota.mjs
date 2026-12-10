// 9/11/2026: daily cap per account and per IP (REVISION.md C5). One Durable Object counts, per UTC day, what each
// account (u:<id>) or anonymous IP (ip:<address>) asks for. QUOTA_MODE "count" only counts; "enforce" refuses:
//  · an account over QUOTA_DAY (300) is refused for the rest of the day;
//  · an account that keeps asking past QUOTA_BAN (600) is BLOCKED: the Worker asks Supabase (zz_quota_ban, 028) to ban
//    that account and close its sessions, and refuses it here for 6 h (its last session cannot outlive that);
//    if Supabase answers that the account is the owner or exempt, it is let through instead;
//  · an anonymous IP over QUOTA_IP_DAY (3000) is refused for the rest of the day (IPs are shared: never banned).
//  · app 170+ sends X-ZZ-Device (a hash of the Android id): when an account is banned its device is banned for a year,
//    so a new account on the same phone or TV gets nothing either.
// Counts live in memory and are saved every 10 requests (Workers Free write budget); a restart can lose a few.
// Any failure lets the request through: a counting problem must never leave the app without links.
const ITEM=/^[A-Za-z0-9._:\/-]{1,200}$/;
const NONCE=/^[a-f0-9]{32}$/,LGRACE_MS=15*60000,HUMAN_WINDOW=30*60000,HCAPTCHA_WINDOW=10*60000;
// 12/11 (Robin, más estricta): a series opened in the last SEEN_DAYS days reopens free and is not counted again (its
// links were already given to that account); before, only the same day.
const SEEN_DAYS=30;
const NETKEY=/^(?:[0-9]{1,3}(?:[.][0-9]{1,3}){3}|[0-9a-f]{1,4}(?::[0-9a-f]{1,4}){3}::)$/;
/** 13/11: one connection: an IPv4 address, or the /64 network of an IPv6 address (a home or phone gets a whole /64, so
 * changing the address inside it does not help). '' when it cannot be read. */
export function netOf(ip){ip=String(ip||'').trim().toLowerCase();if(/^[0-9]{1,3}(?:[.][0-9]{1,3}){3}$/.test(ip))return ip;
 if(!/^[0-9a-f:]{2,39}$/.test(ip)||ip.split('::').length>2)return '';const [head,tail]=ip.split('::'),a=head?head.split(':'):[],b=tail!==undefined&&tail?tail.split(':'):[];
 const groups=tail===undefined?a:[...a,...Array(8-a.length-b.length).fill('0'),...b];if(groups.length!==8||groups.some(g=>!/^[0-9a-f]{1,4}$/.test(g)))return '';
 return groups.slice(0,4).map(g=>g.replace(/^0+(?=.)/,'')).join(':')+'::';}
const KEY=/^(?:u:[A-Za-z0-9-]{1,64}|ip:[0-9A-Fa-f:.]{2,45}|d:[a-f0-9]{32})$/,DEVICE=/^[a-f0-9]{32}$/;
export class Quota{
 constructor(state){this.sql=state.storage.sql;
  this.sql.exec('create table if not exists q(day text not null,user text not null,n integer not null,primary key(day,user))');
  this.sql.exec('create table if not exists marks(key text primary key,kind text not null,until integer not null,at integer not null)');
  // 10/11 (LINK_RULES): distinct link files opened per account and day, and attempts at new ones.
  this.sql.exec('create table if not exists seen(day text not null,user text not null,item text not null,at integer not null,primary key(day,user,item))');
  this.sql.exec('create table if not exists tries(day text not null,user text not null,n integer not null,primary key(day,user))');
  // 11/11 quinta revisión M-05: «soy humano» bound to the account and the series it was asked for. Each 428 carries a
  // one-use challenge (cData of the Turnstile box); only that challenge, back from Siteverify, unlocks it, and it is
  // consumed here (one Durable Object: atomic). A passed check then counts for HUMAN_WINDOW for that account.
  this.sql.exec('create table if not exists challenges(nonce text primary key,user text not null,item text not null,until integer not null)');
  this.sql.exec('create table if not exists humanok(user text primary key,until integer not null)');
  try{this.sql.exec('alter table humanok add column left integer');}catch{} // 12/11: series a check still unlocks
  this.sql.exec('create index if not exists challenges_user_until on challenges(user,until desc)'); // sexta W6-03
  this.sql.exec('create index if not exists seen_user_item on seen(user,item,day)'); // 12/11: reopening within 30 days
  // 13/11 (Robin): challenges whose hCaptcha was solved (respaldo /humano/h); valid 10 minutes, checked with the box.
  this.sql.exec('create table if not exists hpass(nonce text primary key,until integer not null)');
  // 13/11 (Robin): limits and switches set by the owner from the editor; a missing row = the deployed default.
  this.sql.exec('create table if not exists settings(name text primary key,value integer not null,at integer not null)');
  // 17/11 (Robin, «enlace a enlace»): every single link opened (item l:<series>:<key>), per account and per network, and the
  // series whose links one account has nearly all opened today. One-link challenges reuse «challenges» (item = the link).
  this.sql.exec('create table if not exists lseen(day text not null,user text not null,item text not null,series text not null,at integer not null,primary key(day,user,item))');
  this.sql.exec('create index if not exists lseen_user_item on lseen(user,item,day)');
  // 10/12/2026 (Robin/Xero): chapter of each opened link, so trying servers of ONE chapter does not ask «soy humano».
  try{this.sql.exec('alter table lseen add column ch text');}catch{}
  this.sql.exec('create index if not exists lseen_user_series on lseen(day,user,series)');
  this.sql.exec('create table if not exists lfull(day text not null,user text not null,series text not null,primary key(day,user,series))');
  this.sql.exec('create table if not exists ltries(day text not null,user text not null,n integer not null,primary key(day,user))');
  // 10/12/2026 (Xero/Robin): after passing «soy humano» on a link, the next lgrace new links in LGRACE_MS open without asking again.
  this.sql.exec('create table if not exists lgrace(user text primary key,until integer not null,left integer not null)');
  // 10/12/2026 (Robin: «tenemos el límite muy bajo, cámbialo tú mismo»; queja de Xero: con varios servidores caídos «soy humano»
  // sale demasiadas veces). One-time raise, applied once per counter: only makes the check LESS frequent, never lowers a value the
  // owner set higher, and leaves a switched-off rule (lsoft 0) off. The owner can change any of them again from the editor.
  this.sql.exec('create table if not exists once(name text primary key,at integer not null)');
  if(!this.sql.exec("select 1 from once where name='limites-20261210'").toArray().length){
   const now=Date.now(),raise={lsoft:80,lburst:25,lfull:6,lcover:85,lmin:10,lipsoft:400};
   for(const [name,v] of Object.entries(raise)){const row=this.sql.exec('select value from settings where name=?',name).toArray()[0];
    if(!row||row.value>=v||name==='lsoft'&&row.value===0)continue; // no row: the new default below applies
    this.sql.exec('insert into settings(name,value,at) values(?,?,?) on conflict(name) do update set value=excluded.value,at=excluded.at',name,v,now);}
   this.sql.exec("insert into once(name,at) values('limites-20261210',?)",now);}
  this.mem=new Map();this.day='';this.conf=null;}
 settings(){if(!this.conf){this.conf={};for(const r of this.sql.exec('select name,value from settings').toArray())this.conf[r.name]=r.value;}return this.conf;}
 save(day,key,n){this.sql.exec('insert into q(day,user,n) values(?,?,?) on conflict(day,user) do update set n=max(n,excluded.n)',day,key,n);}
 flush(){for(const [k,n] of this.mem){const i=k.indexOf('|');this.save(k.slice(0,i),k.slice(i+1),n);}}
 async fetch(request){
  const u=new URL(request.url),day=new Date().toISOString().slice(0,10),now=Date.now();
  if(day!==this.day){this.flush();this.mem.clear();this.day=day;
   this.sql.exec('delete from q where day<?',new Date(now-14*86400000).toISOString().slice(0,10));this.sql.exec('delete from marks where until<?',now);
   this.sql.exec('delete from seen where day<?',new Date(now-SEEN_DAYS*86400000).toISOString().slice(0,10));this.sql.exec('delete from tries where day<?',new Date(now-14*86400000).toISOString().slice(0,10));
   this.sql.exec('delete from challenges where until<?',now);this.sql.exec('delete from humanok where until<?',now);this.sql.exec('delete from hpass where until<?',now);this.sql.exec('delete from lgrace where until<?',now);
   this.sql.exec('delete from lseen where day<?',new Date(now-SEEN_DAYS*86400000).toISOString().slice(0,10));this.sql.exec('delete from lfull where day<?',day);this.sql.exec('delete from ltries where day<?',day);}
  const key=u.searchParams.get('k')||'';
  // 13/11: hCaptcha solved for a challenge (written only after api.hcaptcha.com confirmed it) and its check.
  if(u.pathname==='/hmark'){const n=u.searchParams.get('n')||'';if(!NONCE.test(n))return new Response('{}',{status:400});this.sql.exec('insert into hpass(nonce,until) values(?,?) on conflict(nonce) do update set until=excluded.until',n,now+HCAPTCHA_WINDOW);return Response.json({ok:true});}
  if(u.pathname==='/hcheck'){const n=u.searchParams.get('n')||'';return Response.json({ok:NONCE.test(n)&&this.sql.exec('select 1 from hpass where nonce=? and until>?',n,now).toArray().length>0});}
  if(u.pathname==='/hit'){
   if(!KEY.test(key))return Response.json({n:0});
   const device=u.searchParams.get('d')||'';
   if(DEVICE.test(device)&&this.sql.exec("select 1 from marks where key=? and kind='ban' and until>?",'d:'+device,now).toArray().length)return Response.json({n:0,banned:true});
   const mark=this.sql.exec('select kind from marks where key=? and until>?',key,now).toArray()[0];
   if(mark)return Response.json({n:0,[mark.kind==='ban'?'banned':'exempt']:true});
   // 23/11 (Aikido): the legacy series path also respects the owner's network bans, like /link and /onelink.
   {const n=u.searchParams.get('ip')||'';if(NETKEY.test(n)&&this.sql.exec("select 1 from marks where key=? and kind='ban' and until>?",'n:'+n,now).toArray().length)return Response.json({n:0,banned:true,net:true});}
   const cap=Number(u.searchParams.get('cap'))||300,ban=Number(u.searchParams.get('ban'))||0,k=day+'|'+key;
   let n=this.mem.get(k);if(n===undefined){const row=this.sql.exec('select n from q where day=? and user=?',day,key).toArray()[0];n=row?row.n:0;}
   n++;this.mem.set(k,n);if(n%10===0||n===cap+1||n===ban+1)this.save(day,key,n);
   return Response.json({n,over:n>cap,ban:ban>0&&n>ban});
  }
  // 10/11 (LINK_RULES): one opening of a link file. Reopening one already opened today is free. A new one is refused
  // past cap distinct (over), needs the "soy humano" check (human) from soft distinct a day or burst in 10 minutes,
  // and an account that keeps trying past ban attempts is banned (ban). Attempts only count new items not sent to the check.
  // 17/11 (Robin): one link at a time. Answers ok | human (+challenge) | over | banned. A link this account already opened
  // in the last 30 days is free. Every NEW link asks the check once the account opened lsoft links today, lburst in 10 min,
  // or nearly all (lcover %, at least lmin) of the links of lfull series. A passed check opens only that one link.
  if(u.pathname==='/onelink'){
   const item=u.searchParams.get('i')||'',series=u.searchParams.get('s')||'',total=Number(u.searchParams.get('t'))||0;
   if(!KEY.test(key)||!/^l:[a-f0-9]{64}:[a-f0-9]{64}$/.test(item)||!/^[a-f0-9]{64}$/.test(series)||item.slice(2,66)!==series||!Number.isSafeInteger(total)||total<1||total>100000)return new Response('{}',{status:400});
   const device=u.searchParams.get('d')||'';
   if(DEVICE.test(device)&&this.sql.exec("select 1 from marks where key=? and kind='ban' and until>?",'d:'+device,now).toArray().length)return Response.json({banned:true});
   const mark=this.sql.exec('select kind from marks where key=? and until>?',key,now).toArray()[0];
   if(mark)return Response.json(mark.kind==='ban'?{banned:true}:{exempt:true,ok:true});
   const net=u.searchParams.get('ip')||'',netKey='n:'+net,hasNet=NETKEY.test(net);
   if(hasNet&&this.sql.exec("select 1 from marks where key=? and kind='ban' and until>?",netKey,now).toArray().length)return Response.json({banned:true,net:true});
   if(this.sql.exec('select 1 from lseen where user=? and item=? and day>=?',key,item,new Date(now-SEEN_DAYS*86400000).toISOString().slice(0,10)).toArray().length)return Response.json({ok:true,seen:true});
   const S=this.settings(),fresh=u.searchParams.get('new')==='1',val=(name,d)=>S[name]??d,ch=/^[0-9]{1,5}$/.test(u.searchParams.get('c')||'')?u.searchParams.get('c'):'',lchap=val('lchap',12);
   const lsoft=val('lsoft',80),lburst=val('lburst',25),lcover=val('lcover',85),lmin=val('lmin',10),lfull=val('lfull',6),lcap=fresh?val('lnewcap',150):val('lcap',400),lipcap=val('lipcap',1500),lipsoft=val('lipsoft',400),lban=val('lban',3),lfast=val('lfast',10);
   const tries=(this.sql.exec('select n from ltries where day=? and user=?',day,key).toArray()[0]?.n||0)+1;
   this.sql.exec('insert into ltries(day,user,n) values(?,?,?) on conflict(day,user) do update set n=excluded.n',day,key,tries);
   // 10/12/2026: far past the daily cap and still asking = a program: banned like the legacy path (owner/exempt let through).
   // revisión: asks Supabase once every 50 attempts at most (a failed ban never turns into a flood of calls).
   if(lban>0&&tries>lcap*lban&&(tries-lcap*lban-1)%50===0)return Response.json({ban:true,tries});
   if(lban>0&&tries>lcap*lban)return Response.json({over:true,tries});
   if(tries>lcap*5)return Response.json({over:true,tries}); // hammering past the cap: refused without more work
   const netNew=hasNet&&!this.sql.exec('select 1 from lseen where day=? and user=? and item=?',day,netKey,item).toArray().length;
   // 17/11 revisión: many accounts behind ONE connection add up: past lipsoft links today from that network, every new link
   // asks the check for all of them (not only the hard cap lipcap).
   const netDistinct=hasNet?this.sql.exec('select count(*) c from lseen where day=? and user=?',day,netKey).toArray()[0].c:0;
   if(netNew&&netDistinct>=lipcap)return Response.json({over:true,net:true});
   const distinct=this.sql.exec('select count(*) c from lseen where day=? and user=?',day,key).toArray()[0].c;
   if(distinct>=lcap)return Response.json({over:true,distinct});
   // 10/12/2026: the soft rules count CHAPTERS (a link without chapter counts alone); the caps above still count every link.
   // A new server of a chapter this account already opened today asks nothing, up to lchap links of that chapter.
   const unit=lchap>0?"count(distinct case when ch is null or ch='' then item else series||':'||ch end)":"count(*)"; // lchap 0: every server counts, as on 17/11
   const chapters=this.sql.exec('select '+unit+' c from lseen where day=? and user=?',day,key).toArray()[0].c;
   const recent=this.sql.exec('select '+unit+' c from lseen where day=? and user=? and at>?',day,key,now-600000).toArray()[0].c;
   const sameCh=ch&&lchap>0?this.sql.exec('select count(*) c from lseen where day=? and user=? and series=? and ch=?',day,key,series,ch).toArray()[0].c:0;
   const full=this.sql.exec('select count(*) c from lfull where day=? and user=?',day,key).toArray()[0].c;
   // 10/12 revisión: the copy signals (nearly whole series, many links from one network) are never relaxed by the same
   // chapter nor by the grace after a check: there every new link keeps asking, as on 17/11.
   // 10/12/2026: lfast new chapters in ONE minute is faster than anybody watches: also a copy signal while it lasts.
   const minute=lfast>0?this.sql.exec('select '+unit+' c from lseen where day=? and user=? and at>?',day,key,now-60000).toArray()[0].c:0;
   const strict=full>=lfull||netNew&&netDistinct>=lipsoft||lfast>0&&minute>=lfast;
   const needs=strict||!(sameCh>=1&&sameCh<lchap)&&(lsoft>0&&chapters>=lsoft||recent>=lburst);
   let passed=false;const hc=u.searchParams.get('hc')||'';
   const lgrace=val('lgrace',10);
   if(needs&&NONCE.test(hc)&&this.sql.exec('select 1 from challenges where nonce=? and user=? and item=? and until>?',hc,key,item,now).toArray().length){this.sql.exec('delete from challenges where nonce=?',hc);passed=true;
    if(lgrace>0&&!strict)this.sql.exec('insert into lgrace(user,until,left) values(?,?,?) on conflict(user) do update set until=excluded.until,left=excluded.left',key,now+LGRACE_MS,lgrace);}
   else if(needs&&!strict&&lgrace>0&&this.sql.exec('select 1 from lgrace where user=? and until>? and left>0',key,now).toArray().length){this.sql.exec('update lgrace set left=left-1 where user=?',key);passed=true;}
   if(needs&&!passed){
    this.sql.exec('delete from challenges where user=? and nonce not in (select nonce from challenges where user=? order by until desc limit 4)',key,key);
    const nonce=[...crypto.getRandomValues(new Uint8Array(16))].map(b=>b.toString(16).padStart(2,'0')).join('');
    this.sql.exec('insert into challenges(nonce,user,item,until) values(?,?,?,?)',nonce,key,item,now+600000);
    return Response.json({human:true,distinct,full,challenge:nonce});}
   this.sql.exec('insert into lseen(day,user,item,series,at,ch) values(?,?,?,?,?,?)',day,key,item,series,now,ch||null);
   if(netNew)this.sql.exec('insert into lseen(day,user,item,series,at) values(?,?,?,?,?) on conflict do nothing',day,netKey,item,series,now);
   const opened=this.sql.exec('select count(*) c from lseen where day=? and user=? and series=?',day,key,series).toArray()[0].c;
   if(opened>=lmin&&opened*100>=total*lcover)this.sql.exec('insert into lfull(day,user,series) values(?,?,?) on conflict do nothing',day,key,series);
   return Response.json({ok:true,distinct:distinct+1});
  }
  if(u.pathname==='/link'){
   const item=u.searchParams.get('i')||'';if(!KEY.test(key)||!ITEM.test(item))return Response.json({ok:true});
   const device=u.searchParams.get('d')||'';
   if(DEVICE.test(device)&&this.sql.exec("select 1 from marks where key=? and kind='ban' and until>?",'d:'+device,now).toArray().length)return Response.json({banned:true});
   const mark=this.sql.exec('select kind from marks where key=? and until>?',key,now).toArray()[0];
   if(mark)return Response.json(mark.kind==='ban'?{banned:true}:{exempt:true,ok:true});
   {const n=u.searchParams.get('ip')||'';if(NETKEY.test(n)&&this.sql.exec("select 1 from marks where key=? and kind='ban' and until>?",'n:'+n,now).toArray().length)return Response.json({banned:true,net:true});}
   if(this.sql.exec('select 1 from seen where user=? and item=? and day>=?',key,item,new Date(now-SEEN_DAYS*86400000).toISOString().slice(0,10)).toArray().length)return Response.json({ok:true,seen:true});
   // 13/11 (Robin): new series per connection and day, every account added up (several accounts, paid captcha solvers or an
   // invented device id still stop here). A series already opened from this connection today does not count again.
   const S=this.settings(),fresh=u.searchParams.get('new')==='1';
   const net=u.searchParams.get('ip')||'',netCap=S.ipcap??(Number(u.searchParams.get('ipcap'))||0),netKey='n:'+net;
   const netNew=NETKEY.test(net)&&netCap>0&&!this.sql.exec('select 1 from seen where day=? and user=? and item=?',day,netKey,item).toArray().length;
   if(netNew&&this.sql.exec('select count(*) c from seen where day=? and user=?',day,netKey).toArray()[0].c>=netCap)return Response.json({over:true,net:true});
   const num=(n,d)=>Number(u.searchParams.get(n))||d,cap=(fresh?S.newcap:S.cap)??num('cap',30),soft=S.soft??num('soft',3),burst=S.burst??num('burst',3),grant=S.grant??num('grant',1),ban=Number(u.searchParams.get('ban'))||0;
   const distinct=this.sql.exec('select count(*) c from seen where day=? and user=?',day,key).toArray()[0].c;
   const recent=this.sql.exec('select count(*) c from seen where day=? and user=? and at>?',day,key,now-600000).toArray()[0].c;
   // 12/11 (Robin): a check no longer opens everything for 30 min: it unlocks «grant» new series within that window.
   // 12/11 (Robin, más estricta): grant is 1: the check only opens the series it was asked for; the next new one asks again.
   const counting=u.searchParams.get('h')==='1',ok=this.sql.exec('select left from humanok where user=? and until>?',key,now).toArray()[0];
   let passed=counting||!!ok&&(ok.left===null||ok.left>0);
   const hc=u.searchParams.get('hc')||'';
   if(!passed&&NONCE.test(hc)&&this.sql.exec('select 1 from challenges where nonce=? and user=? and item=? and until>?',hc,key,item,now).toArray().length){
    this.sql.exec('delete from challenges where nonce=?',hc);
    this.sql.exec('insert into humanok(user,until,left) values(?,?,?) on conflict(user) do update set until=excluded.until,left=excluded.left',key,now+HUMAN_WINDOW,grant);passed=true;}
   const needs=distinct>=soft||recent>=burst;
   if(distinct<cap&&needs&&!passed){
    this.sql.exec('delete from challenges where user=? and nonce not in (select nonce from challenges where user=? order by until desc limit 4)',key,key);
    const nonce=[...crypto.getRandomValues(new Uint8Array(16))].map(b=>b.toString(16).padStart(2,'0')).join('');
    this.sql.exec('insert into challenges(nonce,user,item,until) values(?,?,?,?)',nonce,key,item,now+600000);
    return Response.json({human:true,distinct,challenge:nonce});}
   const row=this.sql.exec('select n from tries where day=? and user=?',day,key).toArray()[0],n=(row?row.n:0)+1;
   this.sql.exec('insert into tries(day,user,n) values(?,?,?) on conflict(day,user) do update set n=excluded.n',day,key,n);
   if(ban>0&&n>ban)return Response.json({ban:true,n,distinct});
   if(distinct>=cap)return Response.json({over:true,n,distinct});
   this.sql.exec('insert into seen(day,user,item,at) values(?,?,?,?)',day,key,item,now);
   if(netNew)this.sql.exec('insert into seen(day,user,item,at) values(?,?,?,?) on conflict do nothing',day,netKey,item,now);
   if(needs&&!counting)this.sql.exec('update humanok set left=coalesce(left,?)-1 where user=?',grant,key);
   return Response.json({ok:true,n,distinct:distinct+1});
  }
  // 10/11: which address apps use (old workers.dev vs zzanime.uk), counted on the signed pointer only.
  if(u.pathname==='/tally'){if(!/^h:(old|new)$/.test(key))return new Response('{}',{status:400});const k=day+'|'+key;let n=this.mem.get(k);if(n===undefined){const row=this.sql.exec('select n from q where day=? and user=?',day,key).toArray()[0];n=row?row.n:0;}n++;this.mem.set(k,n);if(n%10===0)this.save(day,key,n);return Response.json({n});}
  // 13/11 (Robin): owner controls. state = settings + network bans; set = one limit or switch (whitelisted, bounded);
  // ban/unban = an account (u:) or a network (n:) right away (accounts 6 h like the automatic ban, Supabase keeps it for good;
  // networks for the given hours, at most 30 days).
  if(u.pathname==='/admin/state'){const bans=this.sql.exec("select key,until,at from marks where kind='ban' and key like 'n:%' and until>? order by at desc limit 200",now).toArray().map(r=>({net:r.key.slice(2),until:new Date(r.until).toISOString(),at:new Date(r.at).toISOString()}));return Response.json({schema:1,settings:this.settings(),netBans:bans});}
  // 14/11 (Robin): one account's activity for the owner's Ficha: series opened per day (only how many, never which),
  // new-series attempts today, «soy humano» boxes waiting, check passed until, and its ban/exempt mark.
  if(u.pathname==='/admin/user'){const id=u.searchParams.get('u')||'';if(!/^[0-9a-f-]{36}$/.test(id))return new Response('{}',{status:400});const key='u:'+id;this.flush();
   const days=this.sql.exec('select day,count(*) c from seen where user=? group by day order by day desc limit 7',key).toArray().map(r=>({day:r.day,series:r.c}));
   const tries=this.sql.exec('select n from tries where day=? and user=?',day,key).toArray()[0]?.n||0,boxes=this.sql.exec('select count(*) c from challenges where user=? and until>?',key,now).toArray()[0].c;
   const human=this.sql.exec('select until from humanok where user=? and until>?',key,now).toArray()[0],mark=this.sql.exec('select kind,until from marks where key=? and until>?',key,now).toArray()[0];
   // R11-06 (18/11): what the new door («enlace a enlace») counts: links and series per day, new-link attempts today
   const ldays=this.sql.exec('select day,count(*) links,count(distinct series) series from lseen where user=? group by day order by day desc limit 7',key).toArray().map(r=>({day:r.day,links:r.links,series:r.series}));
   const ltries=this.sql.exec('select n from ltries where day=? and user=?',day,key).toArray()[0]?.n||0;
   return Response.json({schema:1,today:{series:days.find(d=>d.day===day)?.series||0,tries,boxes},days,links:{today:{links:ldays.find(d=>d.day===day)?.links||0,series:ldays.find(d=>d.day===day)?.series||0,tries:ltries},days:ldays},humanUntil:human?new Date(human.until).toISOString():null,mark:mark?{kind:mark.kind,until:new Date(mark.until).toISOString()}:null});}
  if(u.pathname==='/admin/set'){const name=u.searchParams.get('name')||'',raw=u.searchParams.get('value'),limits={cap:[1,500],newcap:[1,500],soft:[0,100],burst:[1,100],grant:[1,50],ipcap:[1,5000],hcaptcha:[0,1],lsoft:[0,1000],lburst:[1,1000],lcover:[10,100],lmin:[1,200],lfull:[1,100],lcap:[1,5000],lnewcap:[1,5000],lipcap:[1,50000],lipsoft:[1,50000],lgrace:[0,100],lchap:[0,100],lban:[0,20],lfast:[0,1000]};
   if(!limits[name])return new Response('{}',{status:400});if(raw===''||raw==null){this.sql.exec('delete from settings where name=?',name);this.conf=null;return Response.json({ok:true,settings:this.settings()});}
   const v=Number(raw);if(!Number.isInteger(v)||v<limits[name][0]||v>limits[name][1])return new Response('{}',{status:400});
   this.sql.exec('insert into settings(name,value,at) values(?,?,?) on conflict(name) do update set value=excluded.value,at=excluded.at',name,v,now);this.conf=null;return Response.json({ok:true,settings:this.settings()});}
  // R11-06 (18/11): the owner's «sin límites» / «con límites otra vez» reach the counter at once.
  if(u.pathname==='/admin/exempt'||u.pathname==='/admin/unexempt'){const k=u.searchParams.get('k')||'';if(!/^u:[0-9a-f-]{36}$/.test(k))return new Response('{}',{status:400});
   if(u.pathname==='/admin/unexempt')this.sql.exec("delete from marks where key=? and kind='exempt'",k);
   else this.sql.exec("insert into marks(key,kind,until,at) values(?,'exempt',?,?) on conflict(key) do update set kind='exempt',until=excluded.until,at=excluded.at",k,now+30*86400000,now);
   return Response.json({ok:true});}
  if(u.pathname==='/admin/ban'||u.pathname==='/admin/unban'){const k=u.searchParams.get('k')||'';if(!(/^u:[A-Za-z0-9-]{1,64}$/.test(k)||k.startsWith('n:')&&NETKEY.test(k.slice(2))))return new Response('{}',{status:400});
   if(u.pathname==='/admin/unban'){this.sql.exec("delete from marks where key=? and kind='ban'",k);return Response.json({ok:true});}
   const hours=Math.min(Math.max(Number(u.searchParams.get('hours'))||6,1),720);
   this.sql.exec("insert into marks(key,kind,until,at) values(?,'ban',?,?) on conflict(key) do update set kind='ban',until=excluded.until,at=excluded.at",k,now+hours*3600000,now);return Response.json({ok:true});}
  if(u.pathname==='/mark'){
   const kind=u.searchParams.get('kind');if(!KEY.test(key)||!['ban','exempt'].includes(kind))return new Response('{}',{status:400});
   const until=now+(key.startsWith('d:')?365*86400000:kind==='ban'?6*3600000:30*86400000);
   this.sql.exec('insert into marks(key,kind,until,at) values(?,?,?,?) on conflict(key) do update set kind=excluded.kind,until=excluded.until,at=excluded.at',key,kind,until,now);
   return Response.json({ok:true});
  }
  if(u.pathname==='/report'){
   const cap=Number(u.searchParams.get('cap'))||300,ipCap=Number(u.searchParams.get('ipcap'))||3000;this.flush();
   const rows=this.sql.exec('select day,user,n from q order by day desc,n desc limit 600').toArray();
   const days={};for(const r of rows){const ip=r.user.startsWith('ip:'),d=days[r.day]||={accounts:0,ips:0,over:[],top:0,topIp:0,hosts:{old:0,new:0}};
    if(r.user.startsWith('h:')){d.hosts[r.user.slice(2)]=r.n;continue;}
    if(ip){d.ips++;d.topIp=Math.max(d.topIp,r.n);if(r.n>ipCap&&d.over.length<40)d.over.push({user:r.user,n:r.n});}
    else{d.accounts++;d.top=Math.max(d.top,r.n);if(r.n>cap&&d.over.length<40)d.over.push({user:r.user.replace(/^u:/,''),n:r.n});}}
   const bans=this.sql.exec("select key,until,at from marks where kind='ban' and key like 'u:%' and until>? order by at desc limit 50",now).toArray().map(b=>({user:b.key.replace(/^u:/,''),at:new Date(b.at).toISOString()}));
   const deviceBans=this.sql.exec("select at from marks where kind='ban' and key like 'd:%' and until>? order by at desc",now).toArray().map(b=>({at:new Date(b.at).toISOString()}));
   const links={};for(const r of this.sql.exec('select day,count(*) c from seen group by day,user').toArray()){const d=links[r.day]||={accounts:0,top:0,over50:0};d.accounts++;d.top=Math.max(d.top,r.c);if(r.c>=50)d.over50++;}
   const oneLinks={};for(const r of this.sql.exec('select day,count(*) c,count(distinct series) s from lseen group by day,user').toArray()){const d=oneLinks[r.day]||={accounts:0,top:0,topSeries:0,over100:0};d.accounts++;d.top=Math.max(d.top,r.c);d.topSeries=Math.max(d.topSeries,r.s);if(r.c>=100)d.over100++;}
   return Response.json({schema:1,cap,ipCap,days,links,oneLinks,bans,bannedDevices:deviceBans.length,deviceBans:deviceBans.slice(0,50)});
  }
  return new Response('{}',{status:404});
 }
}
const quotaStub=env=>env.QUOTA.get(env.QUOTA.idFromName('global'));
/** Bans the caller's own account in Supabase (028): {banned:true}, {banned:false} for the owner/exempt, or null. */
export async function banSelf(supabase,key,authorization,fetcher){
 try{const r=await fetcher(supabase+'/rest/v1/rpc/zz_quota_ban',{method:'POST',headers:{apikey:key,Authorization:authorization,'Content-Type':'application/json'},body:JSON.stringify({p_reason:'tope diario superado'}),redirect:'manual',signal:AbortSignal.timeout(10000)});
  return r.status===200?await r.json():null;}catch{return null;}
}
/** true when the request may go on. user: verified account id or ''; ip: CF-Connecting-IP; ban(): banSelf for that account. */
// 10/11 (REVISION-2 N3): banned accounts/devices are remembered here for 10 minutes, so one that keeps hammering does
// not spend the counter's free daily budget (when the counter fails, everything is let through).
const remembered=new Map();
const REMEMBER=600000;
export function forgetBans(){remembered.clear();}
function recall(k,now){const until=remembered.get(k);if(until&&until>now)return true;if(until)remembered.delete(k);return false;}
function remember(k,now){if(remembered.size>5000)remembered.clear();remembered.set(k,now+REMEMBER);}
/** 11/11 (auditoría M-02, DB-03): only a well-formed answer of zz_quota_ban decides. banned===false (owner/exempt) lets
 * through; banned===true bans the account and, then only, its device; anything else (error, null, odd shape) just limits
 * this request: no permanent mark. A failed mark write never changes the decision. */
async function settleBan(stub,key,dev,r,now){
 const ok=r&&typeof r==='object'&&typeof r.banned==='boolean';
 if(ok&&r.banned===false){try{await stub.fetch('https://quota/mark?k='+encodeURIComponent(key)+'&kind=exempt');}catch{}return true;}
 if(ok&&r.banned===true){remember(key,now);try{await stub.fetch('https://quota/mark?k='+encodeURIComponent(key)+'&kind=ban');}catch{}
  if(dev){remember('d:'+dev,now);try{await stub.fetch('https://quota/mark?k=d:'+dev+'&kind=ban');}catch{}}}
 return false;
}
/** fresh: account created in the last 7 days (claim zz_new, 031): smaller daily cap QUOTA_NEW_DAY (60) (REVISION-2 N2). */
// 12/11/2026 auditoría M-03: if the counter cannot answer while the limit is enforced, nothing is let through (before, a
// failing or exhausted counter lifted every limit for the rest of the day). The caller answers 503 Retry-After.
export class QuotaUnavailable extends Error{constructor(){super('Quota counter unavailable');this.code='upstream_503';}}
// 12/11/2026 octava revisión R8-02: with the limit enforced, a missing binding, an identity the counter cannot hold or an
// answer that is not one of the counter's real shapes never means «allowed». R8-01: after a counter failure the next 10 s
// answer 503 without calling it again (one probe after that), so a failing counter is not hammered.
// 12/11 novena revisión R9-01: the 10 s run from the FAILURE (not from when the request started), and when they are over
// only ONE request probes the counter; the others get 503 until it answers. Each admitted request still makes its own
// count: a probe never lets other requests through on its result.
const CIRCUIT_MS=10000,circuit=new WeakMap(),probing=new WeakSet();
const bound=env=>!!env.QUOTA&&typeof env.QUOTA==='object';
function gate(env,now){if(!bound(env))return false;const until=circuit.get(env.QUOTA)||0;if(until>now||until&&probing.has(env.QUOTA))throw new QuotaUnavailable();if(!until)return false;probing.add(env.QUOTA);return true;}
function trip(env){if(bound(env))circuit.set(env.QUOTA,Date.now()+CIRCUIT_MS);}
async function counterJson(env,stub,url){const r=await stub.fetch(url);if(r.status!==200)throw Error('counter status');const x=await r.json();if(!x||typeof x!=='object'||Array.isArray(x))throw Error('counter shape');if(bound(env))circuit.delete(env.QUOTA);return x;}
export async function quotaAllows(env,{user='',ip='',ban=null,device='',fresh=false}={}){
 const enforce=env.QUOTA_MODE==='enforce',now=Date.now();
 if(!env.QUOTA){if(enforce)throw new QuotaUnavailable();return true;}
 const key=user?'u:'+user:ip?'ip:'+ip:'',dev=DEVICE.test(device)?device:'';if(!KEY.test(key))return !enforce;
 if(enforce&&(recall(key,now)||dev&&recall('d:'+dev,now)))return false;
 const probe=enforce?gate(env,now):false;
 try{
  const stub=quotaStub(env),normal=user?Number(env.QUOTA_DAY)||300:Number(env.QUOTA_IP_DAY)||3000,cap=user&&fresh?Number(env.QUOTA_NEW_DAY)||60:normal,banAt=user?Number(env.QUOTA_BAN)||2*normal:0;
  const x=await counterJson(env,stub,'https://quota/hit?k='+encodeURIComponent(key)+'&cap='+cap+'&ban='+banAt+(dev?'&d='+dev:'')+(netOf(ip)?'&ip='+encodeURIComponent(netOf(ip)):''));
  if(x.exempt===true)return true;
  if(x.banned===true){if(enforce)remember(key,now);return !enforce;}
  if(!(Number.isSafeInteger(x.n)&&x.n>=1&&typeof x.over==='boolean'&&typeof x.ban==='boolean'))throw Error('counter shape');
  if(x.ban&&enforce&&ban)return await settleBan(stub,key,dev,await ban(),now);
  return !(x.over&&enforce);
 }catch{if(enforce){trip(env);throw new QuotaUnavailable();}return true;}finally{if(probe)probing.delete(env.QUOTA);}
}
/** Counts one signed-pointer request by address kind ('old' | 'new'); failures are ignored. */
export async function quotaTally(env,kind){if(!env.QUOTA)return;try{await quotaStub(env).fetch('https://quota/tally?k=h:'+kind);}catch{}}
export async function quotaReport(env){return quotaStub(env).fetch('https://quota/report?cap='+(Number(env.QUOTA_DAY)||300)+'&ipcap='+(Number(env.QUOTA_IP_DAY)||3000));}
// 10/11: "soy humano" (Cloudflare Turnstile). The app sends the one-use token of zzanime.uk/humano in X-ZZ-Human;
// siteverify checks it with the secret TURNSTILE_SECRET (never in the code). Any failure means "not checked".
// 11/11 quinta revisión: answers the challenge (cData) the box was opened with, or '' (also when the token is not valid).
// 12/11 (Robin): after the box, the page asks a small picture question («toca el zorro») that has to be answered by hand.
// The page sends «<turnstile token>:q<answer>»; the right answer comes from the challenge (quizTarget). QUIZ_REQUIRED
// switches from «checked when present» (transition, while the old page is still served) to «always required».
const QUIZ_REQUIRED=true; // 12/11 paso 3: the page with the question is live (web afd1d612)
export const quizTarget=nonce=>parseInt(nonce.slice(-2),16)%6;
// 13/11 (Robin): hCaptcha is solved at the same time as the Cloudflare box. The page sends its one-use token with the
// challenge to respaldo /humano/h; api.hcaptcha.com confirms it (secret HCAPTCHA_SECRET, only in zzanime-respaldo) and the
// challenge is marked for 10 minutes. humanOk then also needs that mark. HCAPTCHA_REQUIRED switches from «optional» (while
// the page without hCaptcha may still be cached) to «always»; HCAPTCHA_RULES=required forces it (tests).
const HCAPTCHA_REQUIRED=true; // 13/11 paso 2: página con hCaptcha publicada y probada por Robin
export const HCAPTCHA_SITEKEY='3374dfc8-6f08-4830-88f6-32b271d45404';
export async function hcaptchaVerify(env,token,ip,fetcher){
 if(!env.HCAPTCHA_SECRET||!/^[A-Za-z0-9._-]{10,8192}$/.test(token||''))return false;
 try{const body=new URLSearchParams({secret:env.HCAPTCHA_SECRET,response:token,sitekey:HCAPTCHA_SITEKEY});if(ip)body.set('remoteip',ip);
  const r=await fetcher('https://api.hcaptcha.com/siteverify',{method:'POST',body,signal:AbortSignal.timeout(10000)});if(r.status!==200)return false;
  const x=await r.json();return x?.success===true&&x.hostname==='zzanime.uk';}catch{return false;}
}
export async function hcaptchaMark(env,nonce){if(!NONCE.test(nonce||'')||!env.QUOTA)return false;try{const r=await quotaStub(env).fetch('https://quota/hmark?n='+nonce);return r.status===200;}catch{return false;}}
/** The mark lives in zzanime-respaldo's counter; the editor asks it through its ARCHIVE binding. */
export async function hcaptchaPassed(env,nonce){
 if(!NONCE.test(nonce||''))return false;
 try{const r=env.ARCHIVE?await env.ARCHIVE.fetch(new Request('https://respaldo.zzanime.uk/humano/h?n='+nonce)):await quotaStub(env).fetch('https://quota/hcheck?n='+nonce);
  if(r.status!==200)return false;const x=await r.json();return x?.ok===true;}catch{return false;}
}
// 13/11 (Robin): owner settings (limits, hCaptcha switch) as the Worker sees them; cached 60 s per instance.
let ownerConfCache={at:0,v:null};
export function resetOwnerConf(){ownerConfCache={at:0,v:null};}
export async function ownerConf(env){const now=Date.now();if(ownerConfCache.v&&now-ownerConfCache.at<60000)return ownerConfCache.v;
 let v={};try{const r=await quotaStub(env).fetch('https://quota/admin/state');if(r.status===200){const x=await r.json();if(x&&typeof x.settings==='object')v=x.settings;}}catch{}ownerConfCache={at:now,v};return v;}
/** Owner admin path of the counter (only /admin/...), used by the Workers' owner routes. */
export async function ownerCounter(env,path){if(!/^\/admin\/(?:state|set|ban|unban|user|exempt|unexempt)(?:\?[A-Za-z0-9=&%:._-]{0,300})?$/.test(path))throw Error('admin path');const r=await quotaStub(env).fetch('https://quota'+path);return {status:r.status,body:await r.json().catch(()=>({}))};}
export async function humanOk(env,token,ip,fetcher){
 if(!env.TURNSTILE_SECRET||!/^[A-Za-z0-9._:-]{10,2048}$/.test(token||''))return '';
 const quiz=/^(.+):q([0-5])$/.exec(token);if(quiz)token=quiz[1];else if(QUIZ_REQUIRED)return '';
 try{const body=new URLSearchParams({secret:env.TURNSTILE_SECRET,response:token});if(ip)body.set('remoteip',ip);
  const r=await fetcher('https://challenges.cloudflare.com/turnstile/v0/siteverify',{method:'POST',body,signal:AbortSignal.timeout(10000)});
  if(r.status!==200)return '';const x=await r.json();
  const ok=x?.success===true&&x.hostname==='zzanime.uk'&&x.action==='enlaces'&&typeof x.cdata==='string'&&NONCE.test(x.cdata); /* M-05: origen, acción y reto exactos */
  if(!(ok&&(!quiz||Number(quiz[2])===quizTarget(x.cdata))))return '';
  // 13/11: the owner can switch hCaptcha off from the editor if it ever fails (emergency); the box and the picture stay.
  if((HCAPTCHA_REQUIRED||env.HCAPTCHA_RULES==='required')&&(await ownerConf(env)).hcaptcha!==0&&!await hcaptchaPassed(env,x.cdata))return '';
  return x.cdata;}catch{return '';}
}
/** 17/11 (Robin): one link (item l:<series>:<key>) for one verified account; 'ok' | 'human' | 'limit'. Counter down = closed. */
export async function oneLinkAllows(env,{user='',series='',key='',total=0,fresh=false,device='',human='',out=null,ip='',chapter='',ban=null}={}){
 if(!env.QUOTA)throw new QuotaUnavailable();
 if(!user||!/^[a-f0-9]{64}$/.test(series)||!/^[a-f0-9]{64}$/.test(key))return 'limit';
 const k='u:'+user,dev=DEVICE.test(device)?device:'',now=Date.now();if(!KEY.test(k))return 'limit';
 if(recall(k,now)||dev&&recall('d:'+dev,now))return 'limit';
 const probe=gate(env,now);
 try{
  const q='https://quota/onelink?k='+encodeURIComponent(k)+'&i=l:'+series+':'+key+'&s='+series+'&t='+total+(fresh?'&new=1':'')+(dev?'&d='+dev:'')+(netOf(ip)?'&ip='+encodeURIComponent(netOf(ip)):'')+(/^[0-9]{1,5}$/.test(String(chapter))?'&c='+chapter:'')+(typeof human==='string'&&NONCE.test(human)?'&hc='+human:'');
  const x=await counterJson(env,quotaStub(env),q);
  if(x.ok===true)return 'ok';
  if(x.banned===true){if(!x.net)remember(k,now);return 'limit';}
  if(x.human===true){if(out&&typeof x.challenge==='string'&&NONCE.test(x.challenge))out.challenge=x.challenge;return 'human';}
  if(x.ban===true){if(!ban)return 'limit';let r=null;try{r=await ban();}catch{}return await settleBan(quotaStub(env),k,'',r,now)?'ok':'limit';} // revisión: only the ACCOUNT: the device id is the app's own word and could name someone else's phone
  if(x.over===true)return 'limit';
  throw Error('counter shape');
 }catch{trip(env);throw new QuotaUnavailable();}finally{if(probe)probing.delete(env.QUOTA);}
}
/** LINK_RULES (off|count|enforce): rules on opening links of distinct series/films for one verified account.
 * Answers 'ok', 'human' (needs the check: 428) or 'limit' (429). "count" only records; any failure answers 'ok'.
 * LINK_SOFT (50) distinct a day or LINK_BURST (4) in 10 min need the check; cap LINK_DAY (150), LINK_NEW_DAY (60) for
 * accounts of the last 7 days; past LINK_BAN (300) attempts the account and its device are banned as in quotaAllows. */
export async function linkAllows(env,{user='',item='',fresh=false,device='',ban=null,human='',out=null,ip=''}={}){
 const enforce=env.LINK_RULES==='enforce',now=Date.now();
 if(!env.QUOTA){if(enforce)throw new QuotaUnavailable();return 'ok';}
 if(!user)return enforce?'limit':'ok';
 const key='u:'+user,dev=DEVICE.test(device)?device:'';if(!KEY.test(key)||!ITEM.test(item))return enforce?'limit':'ok';
 if(enforce&&(recall(key,now)||dev&&recall('d:'+dev,now)))return 'limit';
 const probe=enforce?gate(env,now):false;
 try{
  const stub=quotaStub(env),q=enforce?(fresh?'&new=1':'')+'&cap='+(fresh?Number(env.LINK_NEW_DAY)||9:Number(env.LINK_DAY)||30)+'&soft='+(Number(env.LINK_SOFT)||3)+'&burst='+(Number(env.LINK_BURST)||3)+'&grant='+(Number(env.LINK_GRANT)||1)+'&ban='+(Number(env.LINK_BAN)||100)+(typeof human==='string'&&NONCE.test(human)?'&hc='+human:'')+(netOf(ip)?'&ip='+encodeURIComponent(netOf(ip))+'&ipcap='+(Number(env.LINK_IP_DAY)||90):''):'&cap=100000&h=1';
  const x=await counterJson(env,stub,'https://quota/link?k='+encodeURIComponent(key)+'&i='+encodeURIComponent(item)+q+(dev?'&d='+dev:''));
  if(!enforce||x.ok===true)return 'ok';
  if(x.banned===true){if(!x.net)remember(key,now);return 'limit';} // a banned NETWORK does not mark the account
  if(x.human===true){if(out&&typeof x.challenge==='string'&&NONCE.test(x.challenge))out.challenge=x.challenge;return 'human';}
  if(x.ban===true&&ban)return await settleBan(stub,key,dev,await ban(),now)?'ok':'limit';
  if(x.ban===true||x.over===true)return 'limit';
  throw Error('counter shape');
 }catch{if(enforce){trip(env);throw new QuotaUnavailable();}return 'ok';}finally{if(probe)probing.delete(env.QUOTA);}
}
