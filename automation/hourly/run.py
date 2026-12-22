"""Hourly cloud job; real app validation before and after static-only publication."""
from pathlib import Path
import os,sys,json,gzip,hashlib,datetime,subprocess,tempfile,shutil,re,time
from cryptography.hazmat.primitives import serialization,hashes
from cryptography.hazmat.primitives.asymmetric import padding,rsa
from archive_state import load as load_observations,save as save_observations,merge as merge_observations
from archive_state import stamp,validate_collected_series
from no_redirect import NO_REDIRECT
W=Path(__file__).resolve().parent
D=Path(os.environ.get('ZZ_DATA',W/'state')).resolve()
BASE='https://zzanime-respaldo.zzcoredev.workers.dev'
COLLECTION_BATCHES=2
RETRY_SECONDS=15*60
# VOE-only news (≤7 days) are retried hourly, 4 per run: a source fix (e.g. AnimeFLV Mega) must reach new
# chapters within the hour, not after a 6 h backoff.
# Installed APKs reject the whole channel above these (ProviderBackupStore): keep a margin, never exceed.
APP_SERIES_LIMIT=5053
APP_INDEX_BYTES=2*1024*1024-262144
VOE_RECHECK_SECONDS=3600
VOE_RECHECK_LIMIT=4
REVIEW_FAMILIES=('mega','mixdrop')
PROOF_EPISODES=['https://jkanime.net/psyren/1/','https://jkanime.net/dark-summoner-to-dekiteiru/1/']
def sha(b):return hashlib.sha256(b).hexdigest()
def raw(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def put(p,b):p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
def record_recent(state,recent,instant):
 # Homepage presence is a real observation; refreshing old providers is not a release.
 seen=state.setdefault('newsSeen',{})
 for url in recent[:100]:
  if not isinstance(url,str) or not re.fullmatch(r'https://jkanime\.net/[a-zA-Z0-9_-]+/[1-9][0-9]*/',url):continue
  parent=url.rsplit('/',2)[0]+'/'
  if url in state['episodes'] and url in state['listings'].get(parent,{}).get('episodes',[]):seen.setdefault(url,instant.isoformat().replace('+00:00','Z'))
def voe_only_news(state,instant):
 # News seen in the last 7 days that have no root-channel record (only the VOE complement, or nothing).
 out=[]
 for url,seen in sorted(state.get('newsSeen',{}).items(),key=lambda row:str(row[1]),reverse=True):
  try:age=(instant-datetime.datetime.fromisoformat(seen.replace('Z','+00:00'))).total_seconds()
  except (ValueError,TypeError,AttributeError):continue
  if url not in state['episodes'] and 0<=age<=7*86400:out.append(url)
 return out
def command(args,**kw):return subprocess.run(args,check=True,capture_output=True,text=True,encoding='utf-8',**kw).stdout
# 8/12/2026 (Robin): one passing Cloudflare error failed the whole round (run 48159651531) and its reason was lost. The upload
# is the same every time, so it is safe to repeat. This log is PUBLIC: only known codes and words are printed, never wrangler's text.
DEPLOY_WAITS=(20,60)
# 21/12 (seguridad): wrangler is other people's code. It gets only what it needs to deploy, never the signing keys, the
# channel, collector, editor or help keys, nor the GitHub token (the channel key goes in its own file, as before).
DEPLOY_ENV=('PATH','HOME','TMPDIR','TEMP','TMP','LANG','LC_ALL','CI','SYSTEMROOT','USERPROFILE','APPDATA','LOCALAPPDATA','NODE_EXTRA_CA_CERTS','CLOUDFLARE_API_TOKEN')
def deploy_env(env):return {**{k:v for k,v in env.items() if k.upper() in DEPLOY_ENV},'WRANGLER_SEND_METRICS':'false'}
DEPLOY_WORDS=('ECONNRESET','ETIMEDOUT','ENOTFOUND','EAI_AGAIN','fetch failed','timed out','Bad Gateway','Service Unavailable','Gateway Timeout','Internal Server Error','Too Many Requests','Authentication error','malformed response')
def deploy_reason(error):
 text=str(getattr(error,'stdout','') or '')+'\n'+str(getattr(error,'stderr','') or '')
 return {'exit':getattr(error,'returncode',None),'codes':sorted(set(re.findall(r'\[code: ([0-9]{3,6})\]',text)))[:5],'words':[w for w in DEPLOY_WORDS if w.lower() in text.lower()]}
def deploy_channel(args,run=None,pause=time.sleep,**kw):
 for attempt in range(len(DEPLOY_WAITS)+1):
  try:return (run or command)(args,**kw)
  except subprocess.CalledProcessError as error:
   print(json.dumps({'deployFailed':attempt+1,**deploy_reason(error)}),flush=True)
   if attempt==len(DEPLOY_WAITS):raise
   pause(DEPLOY_WAITS[attempt])
def compile_java(runtime,modern=False):
 cp=os.pathsep.join(str(p) for p in (W/'lib').glob('*.jar'))
 command(['javac','-encoding','UTF-8','-cp',cp,'-d',str(runtime),*[str(p) for p in (W/('voe-java' if modern else 'java')).glob('*.java')],str(W/'CloudVerify.java'),*([str(W/'VoeOverlayAudit.java')] if modern else [])])
 return str(runtime)+os.pathsep+cp
def link_health_checks():
 import link_health
 return link_health.policy().get('checks',True) is not False
def last_suspects(options,suspect):
 """16/11/2026 (Robin): options read as deleted go last, the rest keep their order; nothing is removed."""
 return sorted(options,key=lambda o:sha((o['name']+'\0'+o['url']).encode()) in suspect)
def root_options(ep,approved,allow_voe=False,mega_alive=None):
 options=[];seen=set()
 # AnimeFLV lists MEGA and MixDrop under reviewProviders; both count once the real validator approves them
 # (MEGA also needs MEGA's API to read it alive). MixDrop from FLV approved by Robin 31/10/2026.
 review=[dict(p,review=True) for p in ep.get('reviewProviders',[]) if p.get('family') in REVIEW_FAMILIES]
 for provider in ep['providers']+review:
  if provider.get('family')=='voe' and not allow_voe:continue
  if ep.get('sourceSeries','').startswith('https://vww.animeflv.one/') and provider.get('family') not in ['mp4upload','streamwish','vidhide','mega','mixdrop','filemoon',*(['voe'] if allow_voe else [])]:continue
  for link in provider.get('links',[]):
   k=sha((provider['name']+'\0'+link).encode())
   # MEGA from TioAnime or from AnimeFLV's review list counts only once MEGA's API read it alive.
   if provider.get('family')=='mega' and (provider.get('review') or ep.get('sourceSeries','').startswith('https://tioanime.com/')) and k not in (mega_alive or ()):continue
   if not approved.get(k) or k in seen:continue
   seen.add(k);options.append({'family':provider['family'],'name':provider['name'],'url':link})
 return options,seen
def audit_options(cp,episodes):
 queries={}
 for ep in episodes:
  for p in ep.get('providers',[])+[q for q in ep.get('reviewProviders',[]) if q.get('family') in REVIEW_FAMILIES]:
   for url in p.get('links',[]):queries[sha((p['name']+'\0'+url).encode())]={'name':p['name'],'url':url}
 if not queries:return {}
 output=command(['java','-cp',cp,'tv.jkanime.web.RuntimeOptionAudit'],input='\n'.join(json.dumps(v) for v in queries.values()))
 approved={r['key']:r['approved'] for r in map(json.loads,output.splitlines())}
 if set(approved)!=set(queries):raise ValueError('Incomplete real app option validation')
 return approved

def build(state,approved,now,allow_voe=False,plays=None,marks=None,dead=None,mega_alive=None,suspect=None,kept=None,otras=None):
 rows={}
 for url,ep in state['episodes'].items():
  parent=url.rsplit('/',2)[0]+'/'
  listing=state['listings'].get(parent)
  age=(now-datetime.datetime.fromisoformat(ep['observedAt'].replace('Z','+00:00'))).total_seconds()
  # Chapters never expire: they stay published with their real observation date; only links the
  # link checker confirms dead are excluded. Renewal keeps refreshing them, oldest first.
  if not listing or url not in listing['episodes'] or not ep.get('complete') or age<0:continue
  options,seen=root_options(ep,approved,allow_voe,mega_alive)
  # 16/11/2026 (Robin): links the checker reads as deleted are no longer withdrawn; they go last in their chapter
  # (stable order otherwise), so the app tries the working ones first.
  if suspect:options=last_suspects(options,suspect)
  # 11/12/2026 (Robin): links the source no longer lists, after the normal ones (kept_links.py).
  if kept is not None and ep.get('kept'):
   import kept_links
   options=kept_links.add(options,seen,ep,kept,approved)
  # 22/12/2026 (Robin): a living Mega before the chapter's deleted one (mega_otras.py).
  if otras:
   import mega_otras
   options=mega_otras.add(options,seen,url,otras,approved)
  downloads=[x for x in ep.get('downloads',[]) if x.get('name')=='Mega' and x.get('family')=='mega' and re.fullmatch(r'https://(?:www\.)?mega\.nz/(?:#![A-Za-z0-9_-]{8}![A-Za-z0-9_-]{43}|file/[A-Za-z0-9_-]{8}#[A-Za-z0-9_-]{43})',x.get('url','')) and sha((x['name']+'\0'+x['url']).encode()) not in (dead or ())][:8]
  # Extra families for móvil 92+/TV 116+, only next to at least one regular option (older apps drop empty options).
  import extra_options
  extra=extra_options.build(ep,dead or set(),seen,sha) if options else []
  if options:rows.setdefault(parent,[]).append({'url':url,'observedAt':ep['observedAt'],'playbackVerified':False,'options':options,**({'extraOptions':extra} if extra else {}),**({'downloads':downloads} if downloads else {}),**{k:ep[k] for k in ['sourceEpisode','sourceSeries'] if k in ep}})
 recency={parent:max(e['observedAt'] for e in eps) for parent,eps in rows.items()}
 if len(rows)>APP_SERIES_LIMIT:
  # Chapters never expire, so the series count only grows: drop the least recently observed, never the channel.
  rows={parent:rows[parent] for parent in sorted(rows,key=lambda p:recency[p],reverse=True)[:APP_SERIES_LIMIT]}
 available={ep['url'] for eps in rows.values() for ep in eps};news=[]
 for url,observed in sorted(state.get('newsSeen',{}).items(),key=lambda item:item[1],reverse=True):
  try:age=(now-datetime.datetime.fromisoformat(observed.replace('Z','+00:00'))).total_seconds()
  except (ValueError,TypeError):continue
  if url in available and 0<=age<=7*86400:news.append({'url':url,'number':int(url.rstrip('/').rsplit('/',1)[1]),'firstSeenAt':observed})
  if len(news)>=100:break
 index={'schema':1,'createdAt':now.isoformat().replace('+00:00','Z'),'playbackVerified':False,'series':{},'feed':{'schema':1,'episodes':news}};files={}
 for parent,eps in sorted(rows.items()):
  listing=state['listings'][parent]
  row={'schema':1,'series':parent,'listedAt':listing['observedAt'],'listedEpisodes':listing['episodes'],'episodes':sorted(eps,key=lambda e:e['url']),'playbackVerified':False,**{k:listing[k] for k in ['sourceSeries','identityEvidence'] if k in listing}}
  body=raw(row);packed=gzip.compress(body,mtime=0);h=sha(packed);name='series/'+h+'.bin'
  if max(len(body),len(packed))>2097152:raise ValueError('App shard limit')
  files[name]=packed;index['series'][sha(parent.encode())]={'path':name,'sha256':h,'bytes':len(packed),'expandedBytes':len(body),'episodes':len(eps)}
 # 10/11 (app 180): episode lists WITHOUT links, free to read when a ficha opens (channel_gate.mjs only counts series/).
 # 256 buckets by the first two hex digits of the series key keep the file count low; the app reads index['lists'].
 buckets={}
 for parent,eps in rows.items():
  listing=state['listings'][parent]
  buckets.setdefault(sha(parent.encode())[:2],{})[sha(parent.encode())]={'series':parent,'listedAt':listing['observedAt'],'listedEpisodes':listing['episodes'],'episodes':[{'url':e['url'],'observedAt':e['observedAt'],'families':sorted({o['family'] for o in e['options']})} for e in sorted(eps,key=lambda e:e['url'])]}
 index['lists']={}
 for bucket,series in sorted(buckets.items()):
  body=raw({'schema':1,'series':series});packed=gzip.compress(body,mtime=0);h=sha(packed);name='lista/'+h+'.bin'
  files[name]=packed;index['lists'][bucket]={'path':name,'sha256':h,'bytes':len(packed)}
 if not rows:raise ValueError('No approved observations; previous channel retained')
 import schedule,help_chain
 titles=help_chain.titles();index['schedule']=schedule.build(state,available,now,titles)
 # S2: device summaries only count when attested (network-v2) and fresh for this run's clock; otherwise they are left out.
 import signal_policy
 if plays and signal_policy.fresh(plays,now):
  import plays as play_votes
  published_options={
   sha((option['name']+'\0'+option['url']).encode())
   for episodes in rows.values() for episode in episodes
   for group in ('options','extraOptions') for option in episode.get(group,[])
  }
  ranking=play_votes.ranking(plays,set(rows),titles)
  scores=play_votes.scores(plays,published_options)
  if ranking is not None:index['ranking']=ranking
  if scores is not None:index['playScores']=scores
 if marks and signal_policy.fresh(marks,now):
  import skip_marks
  built=skip_marks.build(marks,available)
  if built is not None:index['skipMarks']=built
 while len(raw(index))>APP_INDEX_BYTES:
  # Over the app limit: intro marks and option scores go first, then the least recently observed series.
  if index.pop('skipMarks',None) is not None or index.pop('playScores',None) is not None:continue
  if len(index['series'])<=1:break
  oldest=min(rows,key=lambda p:recency[p]);entry=index['series'].pop(sha(oldest.encode()));files.pop(entry['path'],None);rows.pop(oldest)
 return index,files
# R6-07 (sexta revisión): the proof failure goes to the PUBLIC Actions log. Never copy collector messages there (an
# exception or JSON.parse message can carry an address): only an allow-list of fields with checked values.
_CAUSES={'address-not-found','redirect','rate-limit','access-denied','source-http','identity-mismatch','unlisted-episode','no-approved-provider','options-missing','budget-limit','parser-or-network','observed-options','extra-only','voe-only'}
def _chapter(u):
  m=re.search(r'/([a-z0-9-]{1,120})/([1-9][0-9]{0,4})/?$',str(u))
  return m.group(1)+'/'+m.group(2) if m else 'unrecognised'
def public_diagnostics(errors,diagnostics,keep):
  out={}
  for u in sorted(set(errors or {})|set(diagnostics or {})):
    if not keep(u):continue
    entry={'failed':u in (errors or {})};trace=(diagnostics or {}).get(u)
    for src,v in (trace.items() if isinstance(trace,dict) else []):
      if src not in ('identity','jk','tio','flv') or not isinstance(v,dict):continue
      stage=v.get('stage');status=v.get('status');retry=v.get('retryAt')
      entry[src]={'stage':stage if isinstance(stage,str) and re.fullmatch(r'[a-z-]{1,30}',stage) else 'other',
                  'status':status if type(status) is int and 100<=status<=599 else None,
                  'cause':v.get('cause') if v.get('cause') in _CAUSES else 'other',
                  **({'cachedFailure':True} if v.get('cachedFailure') is True else {}),
                  **({'retryAt':retry} if type(retry) in (int,float) or (isinstance(retry,str) and re.fullmatch(r'[0-9TZ:.+-]{10,35}',retry)) else {})}
    out[_chapter(u)]=entry
  return out
def main():
 with tempfile.TemporaryDirectory() as work:
  run_collection(Path(work))

def run_collection(work):
 cp=None
 D.mkdir(parents=True,exist_ok=True);proof=os.environ.get('ZZ_PROOF')=='true'
 if proof and '--publish' in sys.argv:raise ValueError('La prueba no puede publicar en producción (auditoría S-01)')
 collected=0;recent_added=0;links_changed=0;collection_interrupted=False
 if '--collect' in sys.argv:
  # Collection failure keeps already observed valid data; retry on the next hourly invocation.
  if os.environ.get('ZZ_COLLECTOR_URL'):
   import urllib.request,urllib.error,new_series,help_chain
   state=load_observations(D)
   held_chapters=set(help_chain.held_chapters())
   incidents_path=D/'news-incidents.json';incidents=json.loads(incidents_path.read_bytes()) if incidents_path.exists() else {};primary='not-checked'
   instant=datetime.datetime.now(datetime.timezone.utc)
   put(D/'collection-status.json',raw({'state':'checking','lastAttempt':instant.isoformat().replace('+00:00','Z'),'retryMinutes':RETRY_SECONDS//60}))
   for attempt in range(1 if proof else COLLECTION_BATCHES):
    pending=set(state.get('pending',[]))
    deferred=state.setdefault('deferred',{})
    recent=sorted(state['episodes'].items(),key=lambda row:state.get('newsSeen',{}).get(row[0],''),reverse=True)
    skip=[url for url,ep in recent if (url not in pending or url not in deferred and help_chain.has_stored_options(ep)) and (instant-datetime.datetime.fromisoformat(ep['observedAt'].replace('Z','+00:00'))).total_seconds()<6*86400 and not (ep.get('sourceSeries','').startswith('https://tioanime.com/') and all(p.get('family')=='mega' for p in ep.get('providers',[])))][:2500]
    from voe_channel import fresh_urls,split
    from extra_channel import split as split_extra
    # News seen in the last 7 days without a root-channel record (VOE-only) are rechecked through the
    # source chain with a backoff; historical VOE-only episodes are left to the renewal job.
    voe_fresh=fresh_urls(D,instant.timestamp());recheck=state.setdefault('voeRecheck',{});voe_news=voe_only_news(state,instant)
    for url in list(recheck):
     if url not in voe_news:recheck.pop(url)
    due=[url for url in voe_news if instant.timestamp()-recheck.get(url,0)>=VOE_RECHECK_SECONDS][:VOE_RECHECK_LIMIT]
    skip=skip[:2000]+[url for url in voe_fresh if url not in due]
    skip+=list(url for url,stamp in deferred.items() if instant.timestamp()-stamp<RETRY_SECONDS and url not in skip);retry=[url for url in state.get('pending',[]) if url not in skip][:200]
    # A rejected VOE option must also retry when another provider made its chapter skippable.
    scope_due={url for url in state.get('voeScopePending',[]) if instant.timestamp()-deferred.get(url,0)>=RETRY_SECONDS}
    skip=[url for url in skip if url not in scope_due]
    retry=sorted(scope_due)+[url for url in retry if url not in scope_due];retry=retry[:200]
    retry=(retry+[url for url in due if url not in retry and url not in skip])[:200]
    for url in due:recheck[url]=instant.timestamp()
    # 12/11: the proof always asks for chapter 1 of its two series too, so it does not depend on their latest chapter
    # being on the home pages that day (JK's home may be unreachable from the cloud and the backups list only some).
    # The collector takes at most 2 chapters per call: the other chapters of the two series are skipped so exactly these two enter.
    if proof:retry=PROOF_EPISODES;skip=[u.rsplit('/',2)[0]+'/'+str(n)+'/' for u in PROOF_EPISODES for n in range(2,200)]
    sent_skip=skip[-2500:]
    req=urllib.request.Request(os.environ['ZZ_COLLECTOR_URL'],data=raw({'skip':sent_skip,'retry':retry,'proof':proof,'checkPrimary':attempt==0,**({} if proof else {'newSeries':new_series.rows(D)})}),headers={'Authorization':'Bearer '+os.environ['ZZ_COLLECTOR_KEY'],'Content-Type':'application/json','User-Agent':'ZZAnime-Data/1'},method='POST')
    # A source timeout is deferred, not a successful empty response. Proofs and HTTP/security errors still fail.
    requested_at=time.time()
    try:
     with NO_REDIRECT.open(req,timeout=120) as response:result=json.loads(response.read(2097153))
    except (TimeoutError,urllib.error.URLError) as slow:
     if proof or isinstance(slow,urllib.error.HTTPError) or not (isinstance(slow,TimeoutError) or isinstance(slow.reason,TimeoutError)):raise
     collection_interrupted=True
     put(D/'collection-status.json',raw({'state':'deferred','coverage':'partial','reason':'source-timeout','checkedAt':instant.isoformat().replace('+00:00','Z'),'batch':attempt+1,'completedBatches':attempt,'pending':len(state.get('pending',[])),'collected':collected,'retryMinutes':RETRY_SECONDS//60}))
     print('::warning::Collection source timed out; valid data retained, unfinished batch deferred.')
     break
    if not result.get('passed'):raise ValueError('Cloud source unavailable; previous data retained')
    validate_collected_series(result['state'])
    received=set(result['state']['episodes'])
    if not received.isdisjoint(sent_skip):raise ValueError('Collector returned an excluded episode; previous data retained')
    # Series the collector could not place: verified on TioAnime/AnimeFLV and sent with the next request.
    if not proof:state['pending']=sorted(set(state.get('pending',[]))|set(new_series.verify(D,result.get('unknownSeries',[]),json.loads((Path(__file__).with_name('catalogue.json')).read_bytes()))))
    observed=result['state']
    pending_observed=received & pending
    confirmed=set()
    if pending_observed:
     # A bare or stale observation does not acknowledge a pending chapter or replace its saved options.
     checked_at=time.time()
     for url in pending_observed:
      ep=observed['episodes'][url];parent=url.rsplit('/',2)[0]+'/'
      listing=observed['listings'][parent]
      if ep.get('complete') is not True or listing.get('complete') is not True or not requested_at-60<=stamp(ep.get('observedAt'))<=checked_at or not 0<stamp(listing.get('observedAt'))<=checked_at:
       observed['episodes'].pop(url)
    extra_in,extra_captured=split_extra(D,observed,confirmed=confirmed)
    incoming,voe_captured=split(D,extra_in,isolate_invalid=not proof,confirmed=confirmed)
    scope_rejected=set(incoming.pop('voeScopeRejected',[]))
    regular_retries=pending_observed & incoming['episodes'].keys()
    available_retries=set()
    if regular_retries:
     import mega_check
     if cp is None:cp=compile_java(work/'classes')
     approved=audit_options(cp,(incoming['episodes'][u] for u in regular_retries))
     mega_alive=mega_check.alive(D)
     for url in regular_retries:
      ep=incoming['episodes'][url]
      if root_options(ep,approved,mega_alive=mega_alive)[0]:available_retries.add(url);continue
      if ep.get('extraProviders'):
       # Extras remain usable independently when the regular options fail the app checks.
       _,captured=split_extra(D,{'episodes':{url:{**ep,'providers':[]}},'listings':incoming['listings']},confirmed=confirmed)
       extra_captured+=captured
      # Keep a new, app-approved MEGA candidate for the normal availability check, but leave its retry open.
      if url in confirmed or help_chain.has_stored_options(state['episodes'].get(url,{})) or not root_options(ep,approved,mega_alive=approved)[0]:
       incoming['episodes'].pop(url)
    rejected_parents={u.rsplit('/',2)[0]+'/' for u in pending_observed-incoming['episodes'].keys()-confirmed}
    incoming_parents={u.rsplit('/',2)[0]+'/' for u in incoming['episodes']}
    for parent in rejected_parents-incoming_parents:incoming['listings'].pop(parent,None)
    merge_observations(state,incoming)
    confirmed.update(url for url in available_retries if state['episodes'][url]==incoming['episodes'][url])
    unconfirmed=(pending_observed-confirmed)|scope_rejected
    received-=unconfirmed
    if scope_rejected or state.get('voeScopePending'):
     state['voeScopePending']=sorted((set(state.get('voeScopePending',[]))|scope_rejected)-received)
    incoming['pending']=sorted(set(incoming.get('pending',[]))|unconfirmed)
    voe_captured+=extra_captured;collected+=len(incoming['episodes'])+voe_captured;newly_deferred=[url for url in incoming['pending'] if url not in skip]
    if result.get('primary')!='not-checked':primary=result.get('primary','unknown')
    for url,error in result.get('errors',{}).items():incidents[url]={'lastAttempt':instant.isoformat().replace('+00:00','Z'),'error':error,'sources':result.get('diagnostics',{}).get(url,{}),'retryMinutes':RETRY_SECONDS//60}
    for url in received:incidents.pop(url,None)
    for url in received:deferred.pop(url,None)
    for url in scope_rejected:incidents[url]={'lastAttempt':instant.isoformat().replace('+00:00','Z'),'error':'VOE provider scope','retryMinutes':RETRY_SECONDS//60}
    if scope_rejected:print('::warning::VOE options outside the accepted scope quarantined privately; valid options retained. Chapters:',len(scope_rejected))
    put(incidents_path,raw(incidents))
    for url in newly_deferred:deferred[url]=instant.timestamp()
    for url,ep in result['state']['episodes'].items():
     if url not in held_chapters and (url in received or url in incoming['episodes'] and url not in pending_observed-confirmed):state.setdefault('newsSeen',{}).setdefault(url,ep['observedAt'])
    before_seen=len(state.get('newsSeen',{}));record_recent(state,result.get('recent',[]),instant);recent_added+=len(state.get('newsSeen',{}))-before_seen;state['pending']=sorted((set(state.get('pending',[]))|set(incoming.get('pending',[])))-received);save_observations(D,state,set(incoming['listings']));put(D/'collection-status.json',raw({'state':'complete','coverage':'partial' if incidents else 'collected-candidates','checkedAt':instant.isoformat().replace('+00:00','Z'),'primary':primary,'held':result.get('held',0),'pending':len(state['pending']),'incidents':len(incidents),'collected':collected,'batch':attempt+1,'retryMinutes':RETRY_SECONDS//60,'voeOnly':len(voe_only_news(state,instant)),'voeRecheckPending':len(state.get('voeRecheck',{}))}))
    if not incoming['episodes'] and not newly_deferred:break
   if os.environ.get('ZZ_HELP_URL') and not proof:
    # Device help can suggest retries for missing chapters. The collector verifies them on a later run.
    try:
     help_chain.pull(D,state,instant)
    except Exception as error:print(json.dumps({'helpChainError':type(error).__name__+': '+str(error)[:120]}))
   import link_health as _lh
   if '--publish' in sys.argv and not proof and _lh.policy().get('checks',True) is not False:
    # A few provider pages per run; a failing check never blocks the channel and never claims playback.
    try:
     from link_health import check as check_links
     before=json.loads((D/'link-health.json').read_bytes()).get('last',{}).get('excluded',0) if (D/'link-health.json').exists() else 0;links=check_links(D);links_changed=links['excluded']!=before
    except Exception as error:print(json.dumps({'linkHealthError':type(error).__name__+': '+str(error)[:120]}))
  else:subprocess.run(['node',str(W/'collect.cjs')],env=dict(os.environ,ZZ_DATA=str(D)),check=False,timeout=420)
  # Historical changes remain for renewal's final publish; an empty news check must not redeploy them.
  if ('--news-only' in sys.argv or collection_interrupted) and os.environ.get('ZZ_COLLECTOR_URL') and not proof and collected==0 and recent_added==0 and not links_changed:
   print(json.dumps({'newsUnchanged':True,'historicalPublicationDeferred':True,'aiCalls':0}));return
 state=load_observations(D);now=datetime.datetime.now(datetime.timezone.utc)
 # Undo the obsolete homepage baseline only; preserve collected options and true news observations.
 seed_path=W/'recent-seed.json'
 if seed_path.exists():
  seed_body=seed_path.read_bytes();seed_hash=sha(seed_body)
  if state.get('recentSeedHash')==seed_hash:
   seed=json.loads(seed_body);observed=datetime.datetime.fromisoformat(seed['observedAt'].replace('Z','+00:00')).isoformat().replace('+00:00','Z')
   for url in seed['recent']:
    if state.get('newsSeen',{}).get(url)==observed:state['newsSeen'].pop(url)
   state['recentSeedHash']='removed';save_observations(D,state,set())
 with tempfile.TemporaryDirectory() as tmp:
  tmp=Path(tmp)
  if cp is None:cp=compile_java(work/'classes')
  import kept_links,mega_otras
  otras=mega_otras.load(D)
  approved=audit_options(cp,list(state['episodes'].values())+kept_links.queries(state)+mega_otras.queries(otras))
  if '--publish' in sys.argv and not proof:
   try:print(json.dumps({'keptLinks':kept_links.check(D,state)}))
   except Exception as error:print(json.dumps({'keptLinksError':type(error).__name__}))  # public log: never the text, it could carry a link
  from link_health import exclude
  exclude(D,approved)
  import plays as play_votes
  import skip_marks
  from link_health import excluded_keys,suspect_keys
  import mega_check
  if '--publish' in sys.argv and not proof:
   try:print(json.dumps({'megaCheck':mega_check.check(D,state)}))
   except Exception as error:print(json.dumps({'megaCheckError':type(error).__name__+': '+str(error)[:120]}))
  index,files=build(state,approved,now,plays=play_votes.load(D,now=now),marks=skip_marks.load(D,now=now),dead=excluded_keys(D),mega_alive=mega_check.alive(D),suspect=suspect_keys(D) if link_health_checks() else None,kept=kept_links.load(D),otras=otras)
  _res=locals().get('result') or {}
  if proof and (len(index['series'])!=2 or sum(x['episodes'] for x in index['series'].values())<2):raise ValueError('Two-series proof incomplete; do not activate: '+json.dumps({'index':{k:v.get('episodes') for k,v in index['series'].items()},'collected':{u.split('/')[-3]+'/'+u.split('/')[-2]:sorted({str(p.get('name'))+('' if approved.get(sha((p['name']+chr(0)+l).encode())) else ':no') for p in e.get('providers',[]) for l in p.get('links',[])}) for u,e in state['episodes'].items()},'source':{k:_res.get(k) for k in ('held','primary','requests','cacheHits')},'sources':public_diagnostics(_res.get('errors'),_res.get('diagnostics'),lambda k:'psyren' in k or 'dark-summoner' in k)},ensure_ascii=False))  # sin enlaces (registro público)
  public=(W/'public-key.der').read_bytes()
  private=os.environ.get('ZZ_SIGNING_KEY','')
  key=serialization.load_pem_private_key(private.encode(),None) if private else None
  if key and key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)!=public:raise ValueError('Installed app key differs')
  if not key:
   if '--publish' in sys.argv:raise ValueError('Cloud signing secret missing')
   key=rsa.generate_private_key(public_exponent=65537,key_size=2048);public=key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
  site=tmp/'site';assets=site/'assets'
  digest=sha(raw(index));name='indexes/'+digest+'.bin';files[name]=raw(index)
  import help_chain
  try:wanted=None if proof else help_chain.wanted(state,files,now,help_chain.policy())
  except Exception as error:wanted=None;print(json.dumps({'helpWantedError':type(error).__name__+': '+str(error)[:120]}))
  # Extra signed field: installed readers check only their own keys, so older APKs ignore it.
  import remote_config
  try:
   config=None if proof else remote_config.load(now)
   # Server status from the daily playback probe (branch playback-probe, copied to $RUNNER_TEMP by the workflow).
   try:health=None if proof or config is None else remote_config.provider_health(now)
   except Exception as error:health=None;print(json.dumps({'providerHealthError':type(error).__name__+': '+str(error)[:120]}))
   # 23/11/2026 (Robin): no «caído hoy» from the daily prober; people report dead links instead.
   if health and link_health_checks():config['providerHealth']=health
  except Exception as error:config=None;print(json.dumps({'remoteConfigError':type(error).__name__+': '+str(error)[:120]}))
  payload=raw({'schema':1,'sequence':int(now.timestamp()*1000),'createdAt':now.isoformat().replace('+00:00','Z'),'indexSha256':digest,'indexPath':name,'indexBytes':len(files[name]),'mode':'daily-new',**({'wanted':wanted} if wanted is not None else {}),**({'config':config} if config else {})})
  files['channel.json']=raw({'payload':payload.decode(),'signature':key.sign(payload,padding.PKCS1v15(),hashes.SHA256()).hex()})
  from voe_channel import render
  extra_files,voe_cp,voe_digest=render(D,now,key,tmp)
  files.update(extra_files)
  # /extra/: chapters whose only servers are new families, read by móvil 93+/TV 117+ only.
  import extra_channel
  try:extra_only={} if proof else extra_channel.render(D,now,key,excluded_keys(D))
  except Exception as error:
   if (D/extra_channel.JK_NEWS_FOLDER).exists():
    raise ValueError('Extra publication stopped; the current release was retained') from error
   extra_only={};print(json.dumps({'extraChannelError':type(error).__name__+': '+str(error)[:120]}))
  files.update(extra_only);extra_digest=next((n for n in extra_only if n.startswith('extra/indexes/')),None)
  # /latino/ (16/11/2026): dubbed es-LA links of JK series from the PC's animeav1 copy, read by app 204+ only.
  import latino_channel
  try:latino_only={} if proof else latino_channel.render(D,now,key)
  except Exception as error:latino_only={};print(json.dumps({'latinoChannelError':type(error).__name__+': '+str(error)[:120]}))
  files.update(latino_only);latino_digest=next((n for n in latino_only if n.startswith('latino/indexes/')),None)
  # 23/11/2026: every channel.json also gets channel-v2.json, signed with the new key (channel_v2.py).
  import channel_v2
  v2_added=channel_v2.add(files,public,os.environ.get('ZZ_SIGNING_KEY_V2',''),(W/'public-key-v2.der').read_bytes(),raw)
  if v2_added:print(json.dumps({'channelV2':v2_added}))
  # App 230+ only trusts channel-v2.json: a publication without it would leave those apps without new links.
  if '--publish' in sys.argv and not v2_added:raise ValueError('V2 signing secret missing')
  files['_headers']=b'/channel.json\n  Cache-Control: public, max-age=300, must-revalidate\n/voe/channel.json\n  Cache-Control: public, max-age=300, must-revalidate\n/extra/channel.json\n  Cache-Control: public, max-age=300, must-revalidate\n/latino/channel.json\n  Cache-Control: public, max-age=300, must-revalidate\n/channel-v2.json\n  Cache-Control: public, max-age=300, must-revalidate\n/voe/channel-v2.json\n  Cache-Control: public, max-age=300, must-revalidate\n/extra/channel-v2.json\n  Cache-Control: public, max-age=300, must-revalidate\n/latino/channel-v2.json\n  Cache-Control: public, max-age=300, must-revalidate\n/indexes/*\n  Cache-Control: public, max-age=31536000, immutable\n/series/*\n  Cache-Control: public, max-age=31536000, immutable\n/lista/*\n  Cache-Control: public, max-age=31536000, immutable\n'
  files['robots.txt']=b'# ZZAnime: canal privado de la app. No se permite indexar, recopilar en masa ni entrenar IA.\nUser-agent: *\nContent-Signal: search=no, ai-train=no, ai-input=no\nDisallow: /\n'
  files['index.html']=b'<!doctype html><meta charset="utf-8"><title>ZZAnime</title><p>Canal de datos de ZZAnime.</p>'
  for n,b in files.items():put(assets/n,b)
  put(tmp/'key.der',public)
  proof_result=json.loads(command(['java','-cp',cp,'tv.jkanime.web.CloudVerify',str(assets),str(tmp/'key.der'),str(tmp/'cache')]))
  voe_proof=json.loads(command(['java','-cp',voe_cp,'tv.jkanime.web.CloudVerify',str(assets/'voe'),str(tmp/'key.der'),str(tmp/'voe-cache')])) if voe_cp else None
  content=sha(raw({'series':index['series'],'feed':index['feed'],'voe':voe_digest,**({'extra':extra_digest} if extra_digest else {}),**({'latino':latino_digest} if latino_digest else {}),**({'wanted':[w['url'] for w in wanted]} if wanted else {}),**({'config':config} if config else {})}));prior=json.loads((D/'publication.json').read_bytes()) if (D/'publication.json').exists() else {}
  changed=prior.get('contentSha256')!=content or (now-datetime.datetime.fromisoformat(prior.get('publishedAt','2000-01-01T00:00:00+00:00'))).total_seconds()>86400
  report={**proof_result,'checkedAt':now.isoformat(),'proof':proof,'published':False,'changed':changed,'contentSha256':content,'aiCalls':0,'pcRequired':False,'voe':voe_proof}
  if '--publish' in sys.argv and changed:
   if not os.environ.get('CLOUDFLARE_API_TOKEN') and not (proof and '--local-proof-publication' in sys.argv):raise ValueError('Cloudflare publication secret missing')
   # Keep exactly one prior immutable generation; never publish arbitrary state/private files.
   old=D/'published-assets'
   if old.exists():
    import re
    for p in old.rglob('*.bin'):
     n=p.relative_to(old).as_posix()
     if re.fullmatch(r'(?:voe/|extra/|latino/)?(series|indexes|lista)/[a-f0-9]{64}\.bin',n) and n not in files:put(assets/n,p.read_bytes())
   # 9/11: owner-only editor view (dead links, help status) under /owner/, never in the public GitHub repo (owner_files.py, channel_gate.mjs).
   try:
    import owner_files
    for n,b in owner_files.build(D).items():put(assets/n,b)
   except Exception as error:print(json.dumps({'ownerFilesError':type(error).__name__+': '+str(error)[:120]}))
   if len(list(assets.rglob('*')))>18000 or any(p.stat().st_size>2097152 for p in assets.rglob('*') if p.is_file()):raise ValueError('Static/app limits; paid upgrade forbidden')
   # 169: channel_gate.mjs keeps channel.json public and asks a session (or the cloud key) for the link files once
   # ZZ_CHANNEL_REQUIRE is "true"; until then it only checks. ZZ_CHANNEL_KEY is a GitHub secret, never printed.
   shutil.copyfile(W/'channel_gate.mjs',site/'channel_gate.mjs');shutil.copyfile(W/'quota.mjs',site/'quota.mjs');shutil.copyfile(W/'app_version.mjs',site/'app_version.mjs');shutil.copyfile(W/'device_sig.mjs',site/'device_sig.mjs');shutil.copyfile(W/'vigia.mjs',site/'vigia.mjs')
   if os.environ.get('ZZ_CHANNEL_REQUIRE','true')!='true':raise ValueError('ZZ_CHANNEL_REQUIRE must be "true": the channel never opens without session (auditoría A-03)')
   config={'name':'zzanime-respaldo','routes':[{'pattern':'respaldo.zzanime.uk','custom_domain':True}],'workers_dev':True,'account_id':'3407d07c06229321d34863cf0fdac02d','compatibility_date':'2026-10-26','main':'channel_gate.mjs','assets':{'directory':'./assets','binding':'ASSETS','run_worker_first':True,'not_found_handling':'none'},'vars':{'REQUIRE_SESSION':os.environ.get('ZZ_CHANNEL_REQUIRE','true'),'QUOTA_MODE':os.environ.get('ZZ_QUOTA_MODE') or 'count','QUOTA_DAY':os.environ.get('ZZ_QUOTA_DAY') or '300','LINK_RULES':os.environ.get('ZZ_LINK_RULES') or 'off','LINK_DOOR':'off' if os.environ.get('ZZ_LINK_DOOR')=='off' else 'on','LEGACY_SERIES':'open' if os.environ.get('ZZ_LEGACY_SERIES')=='open' else 'closed','DEVICE_SIG':os.environ.get('ZZ_DEVICE_SIG') if os.environ.get('ZZ_DEVICE_SIG') in ('off','count','enforce') else 'enforce'},'durable_objects':{'bindings':[{'name':'QUOTA','class_name':'Quota'},{'name':'VIGIA','class_name':'Quota','script_name':'zzanime-editor'}]},'migrations':[{'tag':'quota-v1','new_sqlite_classes':['Quota']}],'ratelimits':[{'name':'CHANNEL_LIMIT','namespace_id':'1170','simple':{'limit':60,'period':60}}],'send_metrics':False,'observability':{'enabled':False}}
   put(site/'wrangler.json',raw(config));cli=W/'node_modules/wrangler/bin/wrangler.js'
   # 9/11: the cloud key is a Cloudflare SECRET (not a plain variable visible in the dashboard); file outside site/, never published.
   secrets=[]
   if os.environ.get('ZZ_CHANNEL_KEY'):put(tmp/'channel-secrets.json',raw({'CLOUD_KEY':os.environ['ZZ_CHANNEL_KEY']}));secrets=['--secrets-file',str(tmp/'channel-secrets.json')]
   deploy_channel(['node',str(cli),'deploy','--config',str(site/'wrangler.json'),*secrets],env=deploy_env(os.environ))
   for verification_attempt in range(13):
    try:
     remote=json.loads(command(['java','-cp',cp,'tv.jkanime.web.CloudVerify',str(assets),str(tmp/'key.der'),str(tmp/('remote-cache-'+str(verification_attempt))),BASE,str(old)]))
     if remote!=proof_result:raise ValueError('Remote app result differs')
     if voe_cp:
      remote_voe=json.loads(command(['java','-cp',voe_cp,'tv.jkanime.web.CloudVerify',str(assets/'voe'),str(tmp/'key.der'),str(tmp/('voe-remote-'+str(verification_attempt))),BASE+'/voe',str(old/'voe')]))
      if remote_voe!=voe_proof:raise ValueError('Remote VOE reader differs')
     break
    except (subprocess.CalledProcessError,ValueError) as error:
     # 9/11: show why the remote check failed (Java message only; no keys are ever in it).
     print(json.dumps({'remoteVerify':verification_attempt,'error':str(getattr(error,'stderr','') or error)[-500:]}),flush=True)
     if verification_attempt==12:raise
     time.sleep(25)
   # Retain only current generation in state. The next deployment adds it as its prior generation.
   if old.exists():shutil.rmtree(old)
   for n,b in files.items():put(old/n,b)
   report.update(published=True,verifiedRemote=True,publishedAt=now.isoformat());put(D/'publication.json',raw(report))
   help_chain.record_published(D,wanted,now)
  put(D/'verification.json',raw(report));print(json.dumps(report))
if __name__=='__main__':main()
