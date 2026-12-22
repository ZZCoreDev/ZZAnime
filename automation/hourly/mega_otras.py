"""22/12/2026 (Robin: «Sí, súbelos»): a living Mega found elsewhere for chapters whose own Mega was deleted.

They live in their own file, never inside the chapter's record: its servers, dates and later readings stay exactly as the
source gives them, and deleting the file undoes everything. The living link goes just before the chapter's other Mega links
(the web and the apps try the first one); nothing is removed. Each link was read ALIVE by Mega's API on the PC."""
from pathlib import Path
import hashlib,json,re
from archive_state import stamp
FILE='mega-otras.json'
NAME='Mega';FAMILY='mega'
LINK=re.compile(r'https://mega\.nz/embed/[A-Za-z0-9_-]{8}#[A-Za-z0-9_-]{43}')
SOURCES=('animeav1.com','tioanime.com')
FRESH=7*86400
BATCH=10000
OPTIONS=24  # the app refuses the WHOLE series when a chapter brings more
def key(url):return hashlib.sha256((NAME+'\0'+url).encode()).hexdigest()
def load(folder):
 try:
  data=json.loads((Path(folder)/FILE).read_bytes());links=data['links']
  return {u:r for u,r in links.items() if isinstance(r,dict) and isinstance(r.get('url'),str) and LINK.fullmatch(r['url'])}
 except (OSError,ValueError,KeyError,AttributeError):return {}
def queries(links):
 """As providers, for the app's real validator (audit_options)."""
 return [{'providers':[{'family':FAMILY,'name':NAME,'links':[r['url']]}]} for r in links.values()]
def check_rows(rows):
 if not isinstance(rows,dict) or len(rows)>BATCH:raise ValueError('Bounded Mega import exceeded')
def store(folder,rows,listings,approved,now):
 """Adds the batch's links; an empty url takes one back. Returns (changed chapters, held)."""
 check_rows(rows);links=load(folder);changed=set();held={}
 for episode,r in rows.items():
  parent=episode.rsplit('/',2)[0]+'/'
  if not isinstance(r,dict) or episode not in (listings.get(parent) or {}).get('episodes',[]):held[episode]='Chapter not listed';continue
  if r.get('url')=='':
   if links.pop(episode,None):changed.add(episode)
   continue
  url=r.get('url');at=r.get('checkedAt')
  if not isinstance(url,str) or not LINK.fullmatch(url) or r.get('source') not in SOURCES or not approved.get(key(url)):held[episode]='Mega link not accepted';continue
  if not isinstance(at,str) or not 0<=now.timestamp()-stamp(at)<=FRESH:held[episode]='Mega reading not recent';continue
  row={'url':url,'checkedAt':at,'source':r['source']}
  if links.get(episode)!=row:links[episode]=row;changed.add(episode)
 if changed:
  (Path(folder)/FILE).write_text(json.dumps({'schema':1,'links':links},sort_keys=True,separators=(',',':')),encoding='utf-8')
 return changed,held
def add(options,seen,episode,links,approved):
 """The chapter's options with its recovered Mega before the other Mega links; the same list when there is none."""
 r=links.get(episode);k=key(r['url']) if r else None
 if not r or k in seen or not approved.get(k) or len(options)>=OPTIONS:return options
 seen.add(k);at=next((i for i,o in enumerate(options) if o['family']==FAMILY),len(options))
 return options[:at]+[{'family':FAMILY,'name':NAME,'url':r['url']}]+options[at:]
