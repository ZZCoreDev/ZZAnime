"""11/12/2026 (Robin: «los enlaces se quedan con nosotros»): links a newer reading no longer lists stay with their chapter.

archive_state.merge() keeps them in the chapter's own record («kept»), never mixed with what the source lists today. They are
shown after the normal options and only once their own page reads them ALIVE; what cannot be read is stored, and shown only
when the chapter has nothing else. Nothing here marks, moves or hides a normal link (automatic checks are off since 23/11)."""
from pathlib import Path
import hashlib,json,time
# Families a kept link may have: the ones the sources list in `providers` (VOE and the extra families have their own stores).
FAMILIES=('mega','streamwish','vidhide','mixdrop','mp4upload','streamtape','filemoon')
FILE='kept-links.json'
STORED=24   # per chapter, newest first
SHOWN=6     # per chapter
OPTIONS=24  # the app refuses the WHOLE series when a chapter brings more
DAY=86400
def key(name,url):return hashlib.sha256((name+'\0'+url).encode()).hexdigest()
def same_source(old,new):
 # A chapter read again from ANOTHER source may be there to correct a wrong match: its old links are not trusted.
 return (old.get('sourceSeries') or '')==(new.get('sourceSeries') or '')
def rows(ep):
 out=[]
 for r in ep.get('kept') or []:
  if isinstance(r,dict) and r.get('family') in FAMILIES and isinstance(r.get('name'),str) and 0<len(r['name'])<=70 and isinstance(r.get('url'),str) and r['url'].startswith('https://') and len(r['url'])<=500 and isinstance(r.get('goneAt'),str):
   out.append({k:r[k] for k in ('family','name','url','goneAt')})
 return out
def carry(old,new):
 """The newer record plus the links only the older one had; the same object when there is nothing to keep."""
 listed={u for p in new.get('providers') or [] for u in p.get('links') or []}
 found=rows(new)
 if old and same_source(old,new):
  found+=[{'family':p['family'],'name':p['name'],'url':u,'goneAt':new['observedAt']} for p in old.get('providers') or [] if p.get('family') in FAMILIES and isinstance(p.get('name'),str) for u in p.get('links') or [] if isinstance(u,str) and u.startswith('https://')]+rows(old)
 out=[];seen=set(listed)
 for r in sorted(found,key=lambda r:r['goneAt'],reverse=True):
  if r['url'] not in seen:seen.add(r['url']);out.append(r)
 out=out[:STORED]
 if out==(new.get('kept') or []):return new
 result={k:v for k,v in new.items() if k!='kept'}
 if out:result['kept']=out
 return result
def queries(state):
 """Kept links as providers, for the app's real validator (audit_options)."""
 return [{'providers':[{'family':r['family'],'name':r['name'],'links':[r['url']]} for r in rows(ep)]} for ep in state['episodes'].values() if ep.get('kept')]
def wait(entry):
 tries=entry.get('tries',1)
 return {'alive':30*DAY,'dead':(2 if tries<2 else 60)*DAY}.get(entry.get('state'),(1 if tries<3 else 30)*DAY)
def load(folder):
 try:
  data=json.loads((Path(folder)/FILE).read_bytes());return data['links'] if isinstance(data.get('links'),dict) else {}
 except (OSError,ValueError,KeyError,AttributeError):return {}
def check(folder,state,now=None,limit=12,pause=2.5,fetcher=None,sleep=time.sleep):
 """A few kept links per run, one request at a time; newest losses first."""
 import link_health as h
 now=time.time() if now is None else now;fetcher=fetcher or h.fetch;rules=h.policy();saved=load(folder);found={}
 for ep in state['episodes'].values():
  for r in rows(ep):
   if h.target(r['family'],r['url'],rules):found.setdefault(key(r['name'],r['url']),r)
 links={k:v for k,v in saved.items() if k in found}
 due=sorted((k for k in found if k not in links or now-links[k].get('checkedAt',0)>=wait(links[k])),key=lambda k:(k not in links,found[k]['goneAt']),reverse=True)
 # In turns by server: thousands of links of one closed server never hold back the others.
 lanes={}
 for k in due:lanes.setdefault(found[k]['family'],[]).append(k)
 due=[lane[n] for n in range(limit) for lane in lanes.values() if n<len(lane)][:limit]
 for n,k in enumerate(due):
  if n:sleep(pause)
  r=found[k]
  try:kind=h.classify(r['family'],*fetcher(h.target(r['family'],r['url'],rules)))
  except Exception:kind='unknown'
  before=links.get(k,{});links[k]={'state':kind,'checkedAt':now,'tries':before.get('tries',0)+1 if before.get('state')==kind else 1}
 if links!=saved:(Path(folder)/FILE).write_text(json.dumps({'schema':1,'links':links},sort_keys=True,separators=(',',':')),encoding='utf-8')
 return {'kept':len(found),'checked':len(due),**{s:sum(1 for v in links.values() if v['state']==s) for s in ('alive','dead','unknown')}}
def add(options,seen,ep,health,approved):
 """Kept links of one chapter after its normal options."""
 extra=[]
 for r in rows(ep):
  k=key(r['name'],r['url']);state=(health.get(k) or {}).get('state','unknown')
  if k in seen or not approved.get(k) or state!='alive' and (options or state=='dead'):continue
  seen.add(k);extra.append({'family':r['family'],'name':r['name'],'url':r['url']})
 return options+extra[:max(0,min(SHOWN,OPTIONS-len(options)))]
