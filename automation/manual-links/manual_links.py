"""Daily check of the video links in Robin's editor fichas (public catalogue of zzanime-editor).

A link counts as dead only after two consecutive daily checks see it dead (HTTP 404/410 or the provider's own
"deleted / not found" page). One GitHub issue lists the dead links per ficha; it is updated and closed when none are
left. One request per link per day with a pause between requests; no CAPTCHA, video or ad requests; nothing is hidden
or changed automatically."""
import argparse,json,os,re,subprocess,sys,time,urllib.error,urllib.parse,urllib.request
EDITOR='https://zzanime-editor.zzcoredev.workers.dev'
# 9/11/2026: the editor needs a session for /api/titles; the cloud reads with its own key (X-ZZ-Cloud, GitHub secret
# ZZ_EDITOR_CLOUD_KEY, never printed). Only editor_get sends it, never the provider requests. The editor allows
# 30 fichas a minute per account: one every 2.5 s, and a minute's wait if it still says «slow_down».
TITLE_PAUSE=2.5;SLOW_DOWN_WAIT=61;SLOW_DOWN_TRIES=3
# 17/11/2026 (Robin): with the 917 films the fichas are ~1100: reading them all took longer than the 30-minute job and
# went past the cloud's daily cap (300), so the check was cancelled from 12/11. Now each day reads the next BUDGET fichas
# of the full list (/api/catalogue-all) and the next day goes on from there: every ficha is checked every few days.
BUDGET=250;LINK_BUDGET=600  # at ~2 s per link, 600 links stay well inside the job's time
UA='Mozilla/5.0 (Linux; Android 14; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Mobile Safari/537.36'
MARKERS=('file was deleted','file not found','video not found','file is no longer available','no longer available',
         'has been deleted','video was deleted','file does not exist','the file you were looking for','archivo no encontrado')
TITLE='Enlaces caídos en tus fichas del editor'

def classify(status,body):
    """'dead', 'ok' or 'unknown' from the HTTP status and the first bytes of the page."""
    if status in (404,410):return 'dead'
    if status==200:
        # Visible text only: some providers keep these phrases in data-* attributes or scripts of every page.
        text=re.sub(r'<[^>]*>',' ',re.sub(r'(?is)<(script|style|template)\b.*?</\1>',' ',body)).lower()
        return 'dead' if any(m in text for m in MARKERS) else 'ok'
    return 'unknown'

def fetch(url,timeout=20):
    req=urllib.request.Request(url,headers={'User-Agent':UA,'Accept':'text/html,*/*'})
    try:
        # quinta revisión S-05: provider pages are not followed to other hosts; a 3xx stays «unknown» (never dead).
        with NO_REDIRECT.open(req,timeout=timeout) as r:return r.status,r.read(200000).decode('utf-8','replace')
    except urllib.error.HTTPError as e:return e.code,''
    except Exception:return 0,''

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None
NO_REDIRECT=urllib.request.build_opener(_NoRedirect())  # 11/11 auditoría S-05
def editor_get(path,key,timeout=20):
    # 18/11: only a timeout or dropped connection (-1) or a 5xx is retried twice; redirects and the rest are not.
    import time
    for attempt in range(3):
        status,body=_editor_get(path,key,timeout)
        if status!=-1 and status<500:return status,body
        if attempt<2:time.sleep(3*(attempt+1))
    return (0 if status==-1 else status),body
def _editor_get(path,key,timeout=20):
    req=urllib.request.Request(EDITOR+path,headers={'User-Agent':'ZZAnime-Enlaces/1','Accept':'application/json'})
    # 11/11 auditoría S-05: the cloud key never follows a redirect to another host (unredirected header).
    req.add_unredirected_header('X-ZZ-Cloud',key)
    try:
        with NO_REDIRECT.open(req,timeout=timeout) as r:return r.status,r.read(4*1024*1024).decode('utf-8','replace')
    except urllib.error.HTTPError as e:return e.code,e.read(2000).decode('utf-8','replace')
    except (TimeoutError,ConnectionError):return -1,''
    except urllib.error.URLError as e:return (-1 if isinstance(e.reason,(TimeoutError,ConnectionError)) else 0),''
    except Exception:return 0,''

def fichas(get=None,key=None,sleep=time.sleep,start=0,budget=BUDGET,max_links=LINK_BUDGET,names=None,versions=None):
    """Today's share of the published fichas (from position start, at most budget) with their links; returns
    (fichas, next start, total). Every published ficha with its links. Stops (SystemExit) when any ficha cannot be read: a partial list would
    silently drop links from the memory, and an empty one would report «all fine»."""
    key=os.environ.get('ZZ_EDITOR_CLOUD_KEY','') if key is None else key
    if get is None:
        if not key:raise SystemExit('Falta el secreto ZZ_EDITOR_CLOUD_KEY: sin él el editor no entrega las fichas.')
        get=lambda path:editor_get(path,key)
    status,body=get('/api/catalogue-all')
    if status!=200:raise SystemExit('Catálogo del editor no disponible: '+str(status))
    items=sorted(json.loads(body).get('items',[]),key=lambda i:str(i.get('id','')));total=len(items);start=start%total if total else 0
    if names is not None:names.update(b['title'] for i in items for b in [i.get('body')] if isinstance(b,dict) and isinstance(b.get('title'),str))
    if versions is not None:versions.update((i['id'],i['version']) for i in items if isinstance(i.get('version'),str))
    chosen=[items[(start+i)%total] for i in range(min(budget,total))]
    out=[];unread=[];used=0
    for n,item in enumerate(chosen):
        if sum(len(f['links']) for f in out)>=max_links:break
        used=n+1
        if n:sleep(TITLE_PAUSE)
        for _ in range(SLOW_DOWN_TRIES):
            status,text=get('/api/titles/'+item['id'])
            if status!=429 or 'slow_down' not in text:break
            sleep(SLOW_DOWN_WAIT)
        if status==404:continue  # unpublished between the catalogue and now
        if status!=200:unread.append(f'{item["id"]}: {status} {text[:80]}');continue
        b=json.loads(text).get('body',{})
        chapters=[[o['url'] for o in ep.get('options',[]) if isinstance(o.get('url'),str)] for ep in b.get('episodes',[])]
        out.append({'id':item['id'],'title':b.get('title',''),'links':[u for c in chapters for u in c],'chapters':chapters})
    if unread:raise SystemExit(f'No se pudieron leer {len(unread)} de {len(out)+len(unread)} fichas del editor (la memoria no se toca):\n'+'\n'.join(unread[:10]))
    return out,(start+used)%total if total else 0,total

def update(memory,results):
    """memory {url: consecutive dead days}; returns confirmed dead urls (>=2 days)."""
    # links not checked today keep their count (17/11: each ficha is checked every few days, not every day)
    nxt={u:n for u,n in memory.items() if u not in results}
    for url,state in results.items():
        if state=='dead':nxt[url]=memory.get(url,0)+1
        elif state=='unknown' and url in memory:nxt[url]=memory[url]  # keep the count, do not reset on a timeout
    return nxt,{u for u,n in nxt.items() if n>=2}

def forget(memory,where,empty,names):
    """26/12: a ficha that is no longer published is never read again, so its links stayed in the list for ever."""
    if not names:return
    for u,title in list(where.items()):
        if title not in names:where.pop(u);memory.pop(u,None)
    for title in list(empty):
        if title not in names:empty.pop(title)

def lost(entire,items,memory,versions):
    """27/12: {ficha id: version} of the fichas where EVERY link is confirmed dead. Kept between days (each ficha is read every
    few days); a ficha that changed or was unpublished since then is dropped until it is read again."""
    if not versions:return entire
    for f in items:
        if f['links'] and f['id'] in versions and all(memory.get(u,0)>=2 for u in f['links']):entire[f['id']]=versions[f['id']]
        else:entire.pop(f['id'],None)
    for i,v in list(entire.items()):
        if v=='?' and i in versions:entire[i]=versions[i]  # put by hand (first list, checked on the PC): from here on it counts for this version
        elif versions.get(i)!=v:entire.pop(i)
    return entire

MAX_LOST=540;LOST_SHARE=0.3
def tell_editor(entire,total,key,post=None):
    """The editor marks those fichas for the web and the apps. More than a third at once is a fault of ours or of a server: not sent."""
    if not key or not total or len(entire)>min(MAX_LOST,total*LOST_SHARE):return 'no enviado'
    data=json.dumps({'schema':1,'items':sorted(entire.items())}).encode()
    if post is None:
        def post(data):
            req=urllib.request.Request(EDITOR+'/api/cloud/sin-video',data=data,method='POST',headers={'User-Agent':'ZZAnime-Enlaces/1','Content-Type':'application/json'})
            req.add_unredirected_header('X-ZZ-Cloud',key)
            try:
                with NO_REDIRECT.open(req,timeout=20) as r:return r.status
            except urllib.error.HTTPError as e:return e.code
            except Exception:return 0
    return post(data)

def closed_hosts(results,least=10):
    """Servers where not one link of today's share answers: probably closed or moved (26/12: vidhidepro.com had expired)."""
    seen={}
    for url,state in results.items():
        if state!='unknown':seen.setdefault(urllib.parse.urlsplit(url).hostname or 'enlace',[]).append(state)
    return {h:len(s) for h,s in seen.items() if len(s)>=least and all(x=='dead' for x in s)}

LIMIT=60000  # GitHub refuses an issue over 65536 characters; on 26/12 the list was already at 50759
def report(items,dead,empty=None,closed=None):
    """What matters first: chapters left without any video, then the count per server, then every ficha (cut at LIMIT)."""
    # 11/11 (auditoría S-03): el aviso es público: solo título y servidor, nunca el enlace (está en el editor).
    lines=[];hosts={};host=lambda u:urllib.parse.urlsplit(u).hostname or 'enlace'
    for f in sorted(items,key=lambda x:x['title'].lower()):
        bad=[u for u in f['links'] if u in dead]
        for u in bad:hosts[host(u)]=hosts.get(host(u),0)+1
        if bad:lines.append('- **'+f['title']+'** ('+str(len(bad))+' caídos): '+', '.join(sorted({host(u) for u in bad})))
    if not lines:return ''
    out=[]
    if closed:out+=['## Servidores que hoy no responden a nada','Puede que hayan cerrado o cambiado de dirección.','']+['- '+h+' ('+str(n)+' enlaces mirados)' for h,n in sorted(closed.items())]+['']
    if empty:out+=['## Sin ningún vídeo que funcione','']+['- **'+t+'**: '+str(n)+(' capítulo' if n==1 else ' capítulos') for t,n in sorted(empty.items(),key=lambda x:x[0].lower())]+['']
    out+=['## Caídos por servidor','']+['- '+h+': '+str(n) for h,n in sorted(hosts.items(),key=lambda x:(-x[1],x[0]))]+['','## Todas las fichas con algún enlace caído','']
    size=sum(len(x)+1 for x in out)
    for n,line in enumerate(lines):
        size+=len(line)+1
        if size>LIMIT:out.append('- … y '+str(len(lines)-n)+' fichas más.');break
        out.append(line)
    return '\n'.join(out)[:LIMIT+200]

def gh(*args):return subprocess.run(['gh',*args],check=True,capture_output=True,text=True).stdout

def main():
    a=argparse.ArgumentParser();a.add_argument('--memory',required=True);a.add_argument('--pause',type=float,default=2.0);o=a.parse_args()
    try:memory=json.load(open(o.memory,encoding='utf-8'))
    except Exception:memory={}
    if not isinstance(memory,dict):memory={}
    cursor=memory.pop('__cursor',0);where=memory.pop('__where',{});empty=memory.pop('__empty',{});entire=memory.pop('__entire',{})
    cursor=cursor if isinstance(cursor,int) else 0;where=where if isinstance(where,dict) else {};empty=empty if isinstance(empty,dict) else {};entire=entire if isinstance(entire,dict) else {}
    names=set();versions={}
    items,cursor,total=fichas(start=cursor,names=names,versions=versions);results={}
    for f in items:
        for url in f['links']:
            if url in results:continue
            status,body=fetch(url);results[url]=classify(status,body);time.sleep(o.pause)
    memory,dead=update(memory,results)
    for f in items:
        # a link Robin removed from this ficha is forgotten (it was remembered with this ficha's title)
        for u,t in list(where.items()):
            if t==f['title'] and u not in f['links']:memory.pop(u,None)
        for url in f['links']:where[url]=f['title']
        gone=sum(1 for c in f['chapters'] if c and all(memory.get(u,0)>=2 for u in c))
        if gone:empty[f['title']]=gone
        else:empty.pop(f['title'],None)
    lost(entire,items,memory,versions)
    forget(memory,where,empty,names)
    dead={u for u in dead if u in memory}
    where={u:t for u,t in where.items() if u in memory}  # only the links with a problem are remembered
    json.dump({**memory,'__cursor':cursor,'__where':where,'__empty':empty,'__entire':entire},open(o.memory,'w',encoding='utf-8'),indent=0,sort_keys=True)
    groups={}
    for u in dead:groups.setdefault(where.get(u,'Ficha'),[]).append(u)
    body=report([{'title':t,'links':us} for t,us in groups.items()],dead,empty,closed_hosts(results))
    found=json.loads(gh('issue','list','--state','open','--search',TITLE+' in:title','--json','number,title'))
    number=next((i['number'] for i in found if i['title']==TITLE),None)
    if body:
        text='La comprobación diaria ha visto estos enlaces caídos dos días seguidos. Cámbialos o quítalos en el editor.\n\n'+body
        if number:gh('issue','edit',str(number),'--body',text)
        else:gh('issue','create','--title',TITLE,'--body',text)
    elif number:gh('issue','close',str(number),'--comment','Todos los enlaces de tus fichas responden de nuevo.')
    told=tell_editor(entire,total,os.environ.get('ZZ_EDITOR_CLOUD_KEY',''))
    print(json.dumps({'sin_video':len(entire),'editor':told,'fichas':len(items),'of':total,'next':cursor,'links':len(results),'dead':len(dead),'unknown':sum(v=='unknown' for v in results.values())}))

if __name__=='__main__':main()
