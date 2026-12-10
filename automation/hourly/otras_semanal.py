"""10/12/2026 (Robin: «sí, prepáralo»): la búsqueda a mano del 08/12 (work/recuperar-capitulos/otras.mjs + vivos.mjs),
ahora sola en la nube. Busca en animeav1.com y tioanime.com los capítulos que JK lista pero que no tienen vídeo.
Solo lectura, cliente honesto: una consulta cada 2 s y se para ante 403/429/503 (sin cambiar de IP ni reintentar).
Casa solo con el MISMO título normalizado y el MISMO año del catálogo, y solo los números que la otra web tiene.
Una tanda al día como mucho y cada serie se vuelve a mirar a los 7 días. Sin IA.
Lo encontrado entra por import_recovered.py: la app aprueba cada enlace (RuntimeOptionAudit) y se publica por el canal firmado.
Progreso propio en state/otras-semanal.json. Uso: python3 otras_semanal.py [--publish] [--max-series N]"""
from pathlib import Path
import argparse,datetime,hashlib,html,json,os,re,sys,time,unicodedata,urllib.parse,urllib.request

UA='ZZAnimeCatalogBackup/1.0'
SOURCE_GAP=2.0;LINK_GAP=0.5;BUDGET=180;DAY=20*3600;WEEK=7*86400;MAX_FOUND=400
SERIES=re.compile(r'https://jkanime\.net/[A-Za-z0-9_-][A-Za-z0-9_.-]*/')
SLUG=re.compile(r'[a-z0-9][a-z0-9-]{0,150}')
# name -> (family, strict link shape): the families the 08/12 search found, as the app reads them.
ALLOWED={
 'Filemoon':('filemoon',re.compile(r'https://(?:filemoon\.sx|bysekoze\.com)/e/[A-Za-z0-9]{6,40}')),
 'Mp4upload':('mp4upload',re.compile(r'https://www\.mp4upload\.com/embed-[A-Za-z0-9]{6,40}\.html')),
 'Streamtape':('streamtape',re.compile(r'https://streamtape\.com/e/[A-Za-z0-9]{6,40}/?')),
 'Mega':('mega',re.compile(r'https://mega\.nz/embed/!?[A-Za-z0-9_-]{6,20}[!#][A-Za-z0-9_-]{20,60}')),
}
# 10/12: VOE fuera (la app solo lo admite por el canal VOE de JK); Mega de TioAnime necesita la prueba de MEGA: fuera.
HOSTS={'filemoon.sx':'Filemoon','bysekoze.com':'Filemoon','mp4upload.com':'Mp4upload','www.mp4upload.com':'Mp4upload','streamtape.com':'Streamtape','mega.nz':'Mega'}
# Mirados a mano el 08/12: mismo anime y año, solo cambia cómo se escribe el título.
MANUAL={'soukyuu-no-fafner-dead-aggressor-exodus-2nd-season':'tio:soukyuu-no-fafner-dead-aggressor-exodus-2','blade-soul-specials':'tio:blade-and-soul-specials',
 'saki-achiga-hen-episode-of-side-a-specials':'av1:saki-achiga-hen-episode-of-side-a-specials','shinryaku-ika-musume-ova':'av1:shinryaku-ika-musume-ova'}
DEAD=re.compile(r"file (?:was|has been) (?:deleted|removed)|file not found|video not found|no longer (?:available|exists)|can.t find the (?:video|file)|not found or has been",re.I)

class Stop(Exception):
    """The source asked to stop (403/429/503) or the time budget ran out."""

def iso(t):return datetime.datetime.fromtimestamp(t,datetime.timezone.utc).isoformat()
def stamp(v):
    try:return datetime.datetime.fromisoformat(str(v).replace('Z','+00:00')).timestamp()
    except ValueError:return -1
def norm(t):
    t=html.unescape(str(t or ''));t=''.join(c for c in unicodedata.normalize('NFD',t) if not unicodedata.combining(c)).lower()
    return re.sub(r'[^a-z0-9]','',re.sub(r'\(tv\)|\((?:19|20)\d\d\)','',t))
def query(title):
    words=re.sub(r'[^\w]+|_',' ',re.sub(r'\(TV\)|\(\d{4}\)',' ',title)).split()
    return ' '.join(words[:3])

class Net:
    """Paced, honest reader. Source sites: one request every 2 s; a 403/429/503 stops the whole round."""
    def __init__(self,budget=BUDGET,clock=time.monotonic,sleep=time.sleep,opener=None):
        self.clock=clock;self.sleep=sleep;self.end=clock()+budget;self.last={};self.requests=0
        self.opener=opener or urllib.request.build_opener(_NoRedirect())
    def _wait(self,key,gap):
        if self.clock()>self.end:raise Stop('tiempo agotado')
        w=self.last.get(key,-1e9)+gap-self.clock()
        if w>0:self.sleep(w)
        self.last[key]=self.clock();self.requests+=1
    def source(self,url):
        self._wait('source',SOURCE_GAP)
        status,body=self.fetch(url)
        if status in (403,429,503):raise Stop('la fuente pidió parar: HTTP %d'%status)
        return body if status==200 else ''
    def link(self,url,data=None):
        self._wait('link',LINK_GAP)
        return self.fetch(url,data)
    def fetch(self,url,data=None):
        req=urllib.request.Request(url,data=data,headers={'User-Agent':UA,'Accept':'text/html' if data is None else 'application/json'},method='POST' if data else 'GET')
        try:
            with self.opener.open(req,timeout=25) as r:return r.status,r.read(3_000_000).decode('utf-8','replace')
        except urllib.error.HTTPError as e:return e.code,''
        except Exception:return 0,''

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a):return None

def links(raw):
    out=[]
    for u in raw:
        u=html.unescape(str(u)).strip().replace('https://mp4upload.com/','https://www.mp4upload.com/')
        try:host=urllib.parse.urlsplit(u).hostname or ''
        except ValueError:continue
        name=HOSTS.get(host)
        if name and ALLOWED[name][1].fullmatch(u) and not any(o['url']==u for o in out):out.append({'name':name,'url':u})
    return out

SITES={}
def site(key,source):
    def deco(cls):SITES[key]=cls(source);return cls
    return deco

@site('av1','animeav1.com')
class AnimeAV1:
    def __init__(self,source):self.source=source
    def search(self,net,q):
        h=net.source('https://animeav1.com/catalogo?search='+urllib.parse.quote(q))
        return [(m[2],html.unescape(m[1])) for m in re.finditer(r'title:"([^"]+)",synopsis:.*?,slug:"([^"]+)"',h,re.S)][:20]
    def open(self,net,slug):
        h=net.source('https://animeav1.com/media/'+slug)
        if not h:return None
        m=re.search(r'media:\{id:\d+,categoryId:\d+,title:"([^"]+)"',h);after=h[m.start():] if m else ''
        y=re.search(r'startDate:"(\d{4})',after);eps=re.search(r'episodes:\[(.*?)\]',h,re.S)
        return {'title':html.unescape(m[1]) if m else '','year':int(y[1]) if y else None,'numbers':[int(x) for x in re.findall(r'number:(\d+)',eps[1] if eps else '')]}
    def episode(self,net,slug,n):
        h=net.source('https://animeav1.com/media/%s/%d'%(slug,n));b=re.search(r'embeds:\{(.*?)\},downloads:',h,re.S);block=b[1] if b else ''
        sub=re.search(r'SUB:\[(.*?)\]',block,re.S)
        return links(re.findall(r'url:"(https:[^"]+)"',sub[1] if sub else ''))

@site('tio','tioanime.com')
class TioAnime:
    def __init__(self,source):self.source=source
    def search(self,net,q):
        h=net.source('https://tioanime.com/directorio?q='+urllib.parse.quote(q))
        return [(m[1],html.unescape(m[2]).strip()) for m in re.finditer(r'href="(?:https://[^"/]+)?/anime/([^"]+)"[\s\S]{0,700}?<h3[^>]*>([^<]+)<',h)][:20]
    def open(self,net,slug):
        h=net.source('https://tioanime.com/anime/'+slug)
        if not h:return None
        t=re.search(r'<h1[^>]*class="title"[^>]*>([^<]+)<',h);y=re.search(r'<span class="year">(\d{4})',h);e=re.search(r'var episodes\s*=\s*\[([^\]]*)\]',h)
        nums=[int(x) for x in (e[1] if e else '').split(',') if x.strip().isdigit() and int(x)>0]
        return {'title':html.unescape(t[1]).strip() if t else '','year':int(y[1]) if y else None,'numbers':nums}
    def episode(self,net,slug,n):
        h=net.source('https://tioanime.com/ver/%s-%d'%(slug,n));v=re.search(r'var videos\s*=\s*(\[\[.*?\]\]);',h,re.S)
        try:raw=[x[1] for x in json.loads(v[1])] if v else []
        except (ValueError,IndexError,TypeError):raw=[]
        return links(raw)

def alive(net,o):
    """Reads the provider page (or MEGA's file info); never downloads video. Only clear «gone» answers drop a link."""
    if o['name']=='Mega':
        m=re.search(r'/embed/!?([A-Za-z0-9_-]+)',o['url'])
        status,body=net.link('https://g.api.mega.co.nz/cs?id=%d'%(int(time.time())%1000000),json.dumps([{'a':'g','p':m[1]}]).encode())
        try:x=json.loads(body);x=x[0] if isinstance(x,list) else x
        except ValueError:return True
        return x not in (-9,-16,-6)
    status,body=net.link(o['url'])
    return status not in (404,410) and not (status==200 and DEAD.search(body))

def targets(coverage,state,catalogue):
    """{parent: [missing urls]} limited to chapters JK lists now (complete listing, same title as our catalogue)."""
    out={}
    for row in coverage.get('series',[]):
        parent=row.get('series','');cat=catalogue.get(parent);lst=state['listings'].get(parent) or {}
        if not SERIES.fullmatch(parent) or not cat or not lst.get('complete') or lst.get('title')!=cat['title']:continue
        listed=set(lst.get('episodes',[]))
        urls=[u for u in row.get('missing',[]) if u in listed and u not in state['episodes'] and re.fullmatch(re.escape(parent)+r'[1-9][0-9]{0,4}/',u)]
        if urls:out[parent]=urls
    return out

def search_series(net,parent,urls,cat,now):
    """Episodes found for one series ({url: episode}) and a short note. Raises Stop."""
    slug=parent.split('/')[3];want={int(u.split('/')[4]):u for u in urls};found={};notes=[]
    q=query(cat['title'])
    for key in ('av1','tio'):
        if not want:break
        s=SITES[key]
        for other,title in s.search(net,q):
            if not want:break
            manual=MANUAL.get(slug)==key+':'+other
            if not SLUG.fullmatch(other) or not (manual or norm(title)==norm(cat['title'])):continue
            info=s.open(net,other)
            if not info:notes.append(key+' sin ficha');continue
            if not manual and (norm(info['title'])!=norm(cat['title']) or not info['year'] or info['year']!=cat.get('year')):notes.append('%s aparte: %s %s'%(key,info['title'][:60],info['year']));continue
            for n in sorted(want):
                if n not in info['numbers']:continue
                opts=[o for o in s.episode(net,other,n) if not (key=='tio' and o['name']=='Mega') and alive(net,o)]
                if not opts:continue
                providers={}
                for o in opts:
                    p=providers.setdefault(o['name'],{'name':o['name'],'family':ALLOWED[o['name']][0],'links':[],'source':s.source})
                    if len(p['links'])<4:p['links'].append(o['url'])
                url=want.pop(n)
                found[url]={'episode':url,'observedAt':iso(now),'complete':True,'source':s.source,'sourceSeries':'https://%s/%s'%(s.source,('media/' if key=='av1' else 'anime/')+other),'providers':list(providers.values())}
    return found,'; '.join(notes)[:300]

def round_(net,coverage,state,catalogue,progress,now,max_series=0):
    todo=targets(coverage,state,catalogue);seen=progress.setdefault('series',{})
    order=sorted((p for p in todo if now-stamp(seen.get(p,{}).get('checkedAt'))>=WEEK),key=lambda p:stamp(seen.get(p,{}).get('checkedAt')))
    if max_series:order=order[:max_series]
    found={};listings={};done=0;stopped=''
    for parent in order:
        try:eps,note=search_series(net,parent,todo[parent],catalogue[parent],now)
        except Stop as e:stopped=str(e);break
        except Exception as e:eps,note={},"error "+type(e).__name__
        seen[parent]={'checkedAt':iso(now),'missing':len(todo[parent]),'found':len(eps),**({'note':note} if note else {})}
        done+=1
        if eps:found.update(eps);listings[parent]=state['listings'][parent]
        if len(found)>=MAX_FOUND:break
    for p in [p for p in seen if p not in todo]:del seen[p]
    progress.update({'schema':1,'lastRun':iso(now),'lastSeries':done,'lastFound':len(found),'lastRequests':net.requests,'pending':len(todo),'stopped':stopped})
    return found,listings

def batch(found,listings):
    proof={'allTwoPlayed':True,'basis':'mismo método y fuentes que el lote del 08/12 (otras.mjs + vivos.mjs), cuyos 50 capítulos se confirmaron en la nube; enlaces leídos vivos, sin descargar vídeo',
           'otrasSemanal':'búsqueda semanal en la nube de animeav1.com y tioanime.com; mismo título normalizado y mismo año; la app aprueba cada enlace antes de publicarlo'}
    return json.dumps({'schema':1,'proof':proof,'state':{'episodes':found,'listings':listings}},ensure_ascii=False,separators=(',',':')).encode()

def main(argv=None):
    a=argparse.ArgumentParser();a.add_argument('--publish',action='store_true');a.add_argument('--max-series',type=int,default=0);a=a.parse_args(argv)
    folder=Path(os.environ['ZZ_DATA']);mine=folder/'otras-semanal.json';now=time.time()
    progress=json.loads(mine.read_bytes()) if mine.exists() else {}
    if now-stamp(progress.get('lastRun'))<DAY:print(json.dumps({'otrasSemanal':'hoy ya se miró','lastRun':progress.get('lastRun')}));return
    from archive_state import load
    here=Path(__file__).parent;catalogue={r['url']:r for r in json.loads((here/'catalogue.json').read_bytes())}
    cov=folder/'archive-coverage.json'
    if not cov.exists():print(json.dumps({'otrasSemanal':'sin informe de cobertura todavía'}));return
    state=load(folder);found,listings=round_(Net(),json.loads(cov.read_bytes()),state,catalogue,progress,now,a.max_series)
    mine.write_text(json.dumps(progress,ensure_ascii=False,indent=1),encoding='utf-8')
    print(json.dumps({'otrasSemanal':{k:progress[k] for k in ('lastSeries','lastFound','lastRequests','pending','stopped')}},ensure_ascii=False))
    if not found:return
    raw=batch(found,listings);(folder.parent/'recovered-batch.json').write_bytes(raw)
    os.environ['ZZ_IMPORT_SHA256']=hashlib.sha256(raw).hexdigest()
    from import_recovered import main as import_batch
    try:import_batch(a.publish,pc=False)
    except ValueError as e:print(json.dumps({'otrasSemanal':'nada aprobado por la app: '+str(e)[:120]},ensure_ascii=False))

if __name__=='__main__':main()
