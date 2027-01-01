"""Year, genres and other names of the editor fichas that came without them (Robin, 29/12/2026: «prepara todas»).
Source: Wikidata, public domain (CC0). Every day a few fichas are looked up by their exact title. What is sure goes to the editor,
which shows it only where the ficha has nothing; what is not sure goes there too, for Robin to choose. Nothing is ever written in the
fichas, and nothing about them is written in this public repository or its log.
"""
import datetime,hashlib,json,os,re,sys,time,unicodedata,urllib.error,urllib.parse,urllib.request
EDITOR='https://editor.zzanime.uk';SPARQL='https://query.wikidata.org/sparql?format=json';ENTITIES='https://www.wikidata.org/w/api.php?'
AGENT='Mozilla/5.0 (compatible; CatalogueMetadata/1.0)';PAUSE=3;SLOW=8;BATCH=30;PER_DAY=240;AGAIN=60
FILM={'Q11424','Q24869','Q202866','Q29168811','Q20650540','Q17517379','Q24862','Q506240','Q229390','Q226730','Q24856','Q93204','Q52207399','Q18011172','Q1261214','Q220898','Q10590726','Q26225765','Q28968511','Q97178767','Q17013749'}
SERIES={'Q5398426','Q581714','Q63952888','Q117467246','Q1259759','Q220898','Q113671041','Q526877','Q21188110','Q1107','Q11086742','Q113687694','Q28195059'}
DRAWN={'Q202866','Q29168811','Q20650540','Q17517379','Q581714','Q63952888','Q117467246','Q220898','Q1107','Q11086742','Q113671041','Q113687694','Q28968511','Q10590726'}
WORDS=(('action','accion'),('adventure','aventura'),('comedy','comedia'),('comedic','comedia'),('drama','drama'),('fantasy','fantasia'),('horror','terror'),('science fiction','sci-fi'),('roman','romance'),
       ('mystery','misterio'),('thriller','thriller'),('crime','policial'),('detective','policial'),('police','policial'),('war film','militar'),('military','militar'),('histor','historico'),('music','musica'),
       ('sport','deportes'),('superhero','super-poderes'),('martial arts','artes-marciales'),('parod','parodia'),('mecha','mecha'),('supernatural','sobrenatural'),('psycholog','psicologico'),('vampire','vampiros'),
       ('isekai','isekai'),('slice of life','cosas-de-la-vida'),('magic','magia'),('samurai','samurai'),('space opera','space'))
ADULT=('hentai','porn','erotic')
BUSY=('maxlag','cirrussearch-too-busy-error');RESTS=5
class Rest(Exception):"""The source asks for a rest."""
def ask(url,body=None):
    q=urllib.request.Request(url,data=body,headers={'User-Agent':AGENT,'Accept':'application/json'})
    for turn in range(3):
        try:
            with urllib.request.urlopen(q,timeout=70) as r:return json.loads(r.read(20_000_000))
        except urllib.error.HTTPError as e:
            if e.code in(429,503):
                after=str(e.headers.get('Retry-After') or '');after=int(after) if after.isdigit() else 60
                if turn==2 or after>900:raise Rest('%d after %d'%(e.code,after))
                time.sleep(after+5);continue
            if turn==2 or e.code<500:raise
        except (urllib.error.URLError,TimeoutError):
            if turn==2:raise
        time.sleep(15)
def normal(t):
    t=unicodedata.normalize('NFD',str(t or '').lower());return ' '.join(re.sub(r'[^a-z0-9 ]',' ',re.sub(r"[\u0300-\u036f'’]",'',t).replace('&',' y ')).split())
def api(params,ask,wait):
    """One question to Wikidata. When its copies are behind (maxlag) it asks to wait and try again, and that is what we do."""
    for turn in range(6):
        d=ask(ENTITIES+urllib.parse.urlencode({**params,'format':'json','maxlag':5}))
        if 'error' not in d:return d
        code=str(d['error'].get('code'))
        if code!='maxlag' or turn==5:raise Rest(code)
        wait(20*(turn+1))
def variants(title):
    """The ways Wikidata may write a title: its search is exact, capital letters included."""
    t=re.sub(r'\s*\([^)]*\)\s*$','',title).strip();out=[title.strip(),t]
    for a,b in ((': ',' - '),(' - ',': '),(': ',', '),(': ','. '),('. ',': '),('Scooby Doo','Scooby-Doo'),('Scooby-Doo','Scooby Doo'),(' y ',' & '),(' & ',' y '),('¡',''),('…','...')):
        if a in t:out.append(t.replace(a,b))
    m=re.match(r'(.+?): (.)(.*)',t)
    if m:out+=[m[1]+': '+m[2].swapcase()+m[3],m[1]+' '+m[2].lower()+m[3]]
    small=re.sub(r'\b(De|Del|La|El|Los|Las|Y|En|Con|Un|Una|A|Al|Por|Para)\b',lambda x:x[1].lower() if x.start() else x[1],t);out+=[small,t[:1].upper()+t[1:].lower()]
    return list(dict.fromkeys(x for x in out if len(x)>1))[:14]
def quote(t):return '"'+t.replace('\\','\\\\').replace('"','\\"').replace('\n',' ')+'"'
def candidates(titles,ask,wait):
    """title -> Wikidata items with exactly that name."""
    of={}
    for t in titles:
        for v in variants(t):of.setdefault(v,set()).add(t)
    values=' '.join(quote(v)+'@'+l for v in of for l in('es','en','mul'));wait(PAUSE)
    q='SELECT DISTINCT ?t ?i WHERE{VALUES ?t{%s} {?i rdfs:label ?t}UNION{?i skos:altLabel ?t} ?i wdt:P31 ?c. VALUES ?c{%s}}'%(values,' '.join('wd:'+c for c in sorted(FILM|SERIES)))
    found={}
    for b in ask(SPARQL,urllib.parse.urlencode({'query':q}).encode())['results']['bindings']:
        for t in of.get(b['t']['value'],()):found.setdefault(t,set()).add(b['i']['value'].rsplit('/',1)[-1])
    return found
def search(title,ask,wait):
    """For the titles that are not written exactly the same (capitals, accents): the items that begin like that."""
    words=re.sub(r'\([^)]*\)\s*$','',title).strip();wait(SLOW)
    d=api({'action':'wbsearchentities','search':words[:120],'language':'es','uselang':'es','type':'item','limit':10},ask,wait)
    return [x['id'] for x in d.get('search') or [] if re.fullmatch(r'Q\d+',x.get('id',''))]
SMALL={'la','el','los','las','de','del','y','and','the','of','a','en','un','una','pelicula','movie','film'}
def alike(title,names):
    """2 the same name, 1 it looks like it (the numbers must be the same), 0 no."""
    t=normal(re.sub(r'\([^)]*\)\s*$','',title));mine=set(t.split())-SMALL;best=0
    for n in names:
        k=normal(n)
        if k and k in(t,normal(title)):return 2
        other=set(k.split())-SMALL
        if mine and other and {w for w in mine if w.isdigit()}=={w for w in other if w.isdigit()} and len(mine&other)/len(mine|other)>=.6:best=1
    return best
def entities(ids,props,ask,wait):
    out={};ids=sorted(ids)
    for i in range(0,len(ids),50):
        wait(SLOW);d=api({'action':'wbgetentities','ids':'|'.join(ids[i:i+50]),'props':props,'languages':'es|en|ja|es-419|mul'},ask,wait)
        out.update(d.get('entities') or {})
    return out
def values(e,prop):
    rows=(e.get('claims') or {}).get(prop,[]);best=[r for r in rows if r.get('rank')!='deprecated']
    return [r['mainsnak']['datavalue']['value'] for r in best if 'datavalue' in r.get('mainsnak',{})]
def ids_of(e,prop):return [v['id'] for v in values(e,prop) if isinstance(v,dict) and 'id' in v]
def year_of(e):
    ys=[int(v['time'][1:5]) for p in('P577','P580') for v in values(e,p) if v.get('precision',0)>=9 and re.match(r'\+\d{4}',v.get('time',''))];return min(ys) if ys else 0
UNITS={'Q7727':1,'Q11574':1/60,'Q25235':60}
def minutes_of(e):
    """How long a film lasts, in minutes. 0 when it is not said, or when what is said does not agree."""
    rows=[r for r in (e.get('claims') or {}).get('P2047',[]) if r.get('rank')!='deprecated'];best=[r for r in rows if r.get('rank')=='preferred'] or rows;out=[]
    for r in best:
        v=((r.get('mainsnak') or {}).get('datavalue') or {}).get('value')
        try:m=round(float(v['amount'])*UNITS[str(v['unit']).rsplit('/',1)[-1]])
        except (TypeError,KeyError,ValueError):continue
        if 1<=m<=400:out.append(m)
    return min(out) if out and max(out)-min(out)<=max(5,min(out)//10) else 0
RATINGS=('P3306','P2629','P1981','P1657')
def years_of(label):
    """The age an official rating says, as 0 (everybody), 7, 12, 16 or 18. None when it is not one of the known ones."""
    t=str(label or '').strip().lower();m=re.fullmatch(r'(?:fsk|not recommended for (?:children|people|audiences|persons) under|(?=\d+a? certificate)) ?(\d{1,2})a?(?: certificate| years?)?',t)
    n={'general audiences':0,'g':0,'u certificate':0,'pg':7,'pg certificate':7,'pg-13':12,'r':16,'nc-17':18}.get(t,int(m[1]) if m else None)
    return None if n is None else next(a for top,a in((0,0),(7,7),(13,12),(16,16),(99,18)) if n<=top)
def age_of(e,names):
    """The Spanish rating of a film; without it, the most careful of the British, German and American ones. -1: nobody says it."""
    got={p:[a for a in(years_of(names.get(i)) for i in ids_of(e,p)) if a is not None] for p in RATINGS};first=got['P3306'] or [a for p in RATINGS[1:] for a in got[p]]
    return max(first) if first else -1
def slugs(names):
    out=[]
    for n in names:
        for word,slug in WORDS:
            if word in n and slug not in out and not(word=='roman' and 'romance' not in n and 'romantic' not in n):out.append(slug)
    return out[:6]
def candidate(qid,e,genre_names,title):
    kinds=set(ids_of(e,'P31'));g=[genre_names.get(i,'') for i in ids_of(e,'P136')];lab=e.get('labels') or {};al=e.get('aliases') or {}
    names=[lab.get(l,{}).get('value') for l in('es','en')]+[v.get('text') for v in values(e,'P1476') if isinstance(v,dict)]+[a['value'] for l in('es','en') for a in al.get(l,[])]
    seen={normal(title)};other=[]
    for n in names:
        k=normal(n)
        if n and len(k)>=3 and len(n)<=80 and k not in seen:seen.add(k);other.append(n)
    every=[v['value'] for v in lab.values() if 'value' in v]+[a['value'] for v in al.values() for a in v]+[v.get('text') for v in values(e,'P1476') if isinstance(v,dict)]
    return {'q':qid,'alike':alike(title,every),'year':year_of(e),'min':minutes_of(e) if kinds&FILM else 0,'age':age_of(e,genre_names) if kinds&FILM else -1,'genres':slugs(g),'names':other[:4],'film':bool(kinds&FILM),'series':bool(kinds&SERIES),'drawn':bool(kinds&DRAWN) or any('anim' in x for x in g),
            'adult':any(w in x for x in g for w in ADULT),'about':((e.get('descriptions') or {}).get('es') or (e.get('descriptions') or {}).get('en') or {}).get('value','')[:120]}
def decide(row,found):
    """(sure, doubts). Sure: the only one that can be. In doubt, up to four for Robin to choose."""
    year=row.get('year') or 0;right=[c for c in found if not c['adult'] and (c['film'] if row['kind']=='movie' else c['series'])]
    near=[c for c in right if c['alike']==1 and (not year or not c['year'] or abs(c['year']-year)<=1)];right=[c for c in right if c['alike']==2]
    if year:right=[c for c in right if not c['year'] or abs(c['year']-year)<=1]
    drawn=[c for c in right if c['drawn']]
    if len(right)==1 and (drawn or year and right[0]['year']):return right[0],[]
    # Several with that name: the drawn one, unless the name is so common that it says nothing.
    if len(drawn)==1 and (year or len(normal(row['title']).split())>=3):return drawn[0],[]
    return None,sorted((c for c in right or near if c['year'] or c['about']),key=lambda c:(not c['drawn'],-(c['year'] or 0)))[:4]
def look(rows,ask=ask,wait=time.sleep,limits=None):
    """id -> (sure, doubts) for these fichas. Once the second search is told to rest (limits), only the exact one goes on that day."""
    limits={} if limits is None else limits
    found=candidates([r['title'] for r in rows],ask,wait)
    for r in rows:
        if r['title'] not in found and not limits.get('search'):
            while True:
                try:found[r['title']]=set(search(r['title'],ask,wait));break
                except Rest as e:
                    if str(e) not in BUSY or limits.get('rests',0)>=RESTS:limits['search']=str(e);break
                    limits['rests']=limits.get('rests',0)+1;wait(300)  # 01/01/2027: it is busy for a while, not closed: a real rest and the same title again
    if limits.get('search'):rows=[r for r in rows if r['title'] in found]  # the others, another day
    qids={q for s in found.values() for q in s}
    e=entities(qids,'labels|aliases|claims|descriptions',ask,wait) if qids else {}
    g={i for x in e.values() for p in('P136',)+RATINGS for i in ids_of(x,p)};names={k:((v.get('labels') or {}).get('en') or {}).get('value','').lower() for k,v in (entities(g,'labels',ask,wait) if g else {}).items()}
    return {r['id']:decide(r,[candidate(q,e[q],names,r['title']) for q in sorted(found.get(r['title'],())) if q in e]) for r in rows}
def zero(row):return any(str(a).startswith('capitulo-0:') for a in (row.get('body') or {}).get('aliases') or [])
def gaps(row):
    """What the ficha itself does not have (what was filled in by this task does not count as written)."""
    b=row.get('body') or {};auto=row.get('auto') or [];return [k for k in('year','genres','aliases')+(('minutes',) if b.get('kind')=='movie' else ()) if k in auto or not b.get(k)]
def turn_of(row,today):return hashlib.sha256((today.isoformat()+row['id']).encode()).digest()
def pick(rows,seen,today,limit=PER_DAY):
    """The fichas to look up today: with gaps, and never seen, with another title or seen long ago."""
    old=(today-datetime.timedelta(days=AGAIN)).isoformat();new=[];again=[]
    for r in rows:
        b=r.get('body') or {};t=str(b.get('title') or '').strip()
        if not t or len(t)>200 or any(ord(c)<32 for c in t) or zero(r) or not gaps(r):continue
        s=seen.get(r['id']);x={'id':r['id'],'title':t,'kind':'movie' if b.get('kind')=='movie' else 'series','year':0 if 'year' in gaps(r) else int(b['year'])}
        if not s or s.get('t')!=t:new.append(x)
        elif str(s.get('d'))<=old:again.append((str(s['d']),x))
    new.sort(key=lambda x:turn_of(x,today))  # others first every day: the ones left without an answer do not hold up the rest
    return (new+[x for _,x in sorted(again,key=lambda p:p[0])])[:limit]
def short(c):return {'q':c['q'],'y':c['year'],'g':c['genres'],'n':c['names'],'a':c['about'],'e':c.get('age',-1),**({'m':c['min']} if c.get('min') else {})}
def editor(path,key,body=None):
    # X-ZZ-Editor: the whole list. Without it the «Episodio 0» fichas are left out, as for the old apps.
    q=urllib.request.Request(EDITOR+path,data=None if body is None else json.dumps(body).encode(),headers={'X-ZZ-Cloud':key,'X-ZZ-Editor':'1','User-Agent':'ZZAnime-Fichas/1','Content-Type':'application/json'})
    with urllib.request.urlopen(q,timeout=60) as r:return json.loads(r.read(60_000_000))
def lengths(asked,ask=ask,wait=time.sleep):
    """31/12/2026: the films already known (id -> Wikidata number) that still have no length or no age: straight by their number, without searching."""
    e=entities(set(asked.values()),'claims',ask,wait) if asked else {}
    film={q for q in e if set(ids_of(e[q],'P31'))&FILM};g={i for q in film for p in RATINGS for i in ids_of(e[q],p)}
    names={k:((v.get('labels') or {}).get('en') or {}).get('value','') for k,v in (entities(g,'labels',ask,wait) if g else {}).items()}
    return [{'id':i,'q':q,'m':minutes_of(e[q]) if q in film else 0,'e':age_of(e[q],names) if q in film else -1} for i,q in asked.items() if q in e]
def synopses(rows,meta):
    """30/12/2026: the «Episodio 0» fichas that only say so get the synopsis of their series, which is already in our catalogue."""
    of={k.lower():v[4].strip() for k,v in meta.items() if isinstance(v,list) and len(v)>4};out=[]
    for r in rows:
        b=r.get('body') or {};t=str(b.get('title') or '').strip();slug=next((a[11:].lower() for a in b.get('aliases') or [] if str(a).startswith('capitulo-0:')),'');s=of.get('https://jkanime.net/%s/'%slug,'')
        mine=str(b.get('synopsis') or '').strip()
        if slug and t and 30<=len(s)<=600 and not any(ord(c)<32 for c in s) and ('synopsis' in(r.get('auto') or []) or not mine or re.fullmatch(r'Episodio 0 de .{1,200}\.',mine)):out.append({'id':r['id'],'t':t,'s':s})
    return out[:200]
def series_meta():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','hourly','series-meta.json'),encoding='utf8') as f:return json.load(f)
def run(key,today,editor=editor,look=look,say=print,meta=series_meta,lengths=lengths):
    was=editor('/api/cloud/fichas',key);seen=was.get('seen') or {};rows=editor('/api/catalogue-all',key).get('items') or []
    if len(rows)<100:raise ValueError('few fichas')  # an empty answer must not make it forget everything
    every=[r['id'] for r in rows];todo=pick(rows,seen,today);sure=doubt=done=long=aged=0;rest='';limits={}
    try:
        asked={i:q for i,q in (was.get('q') or {}).items() if re.fullmatch(r'Q[1-9]\d{0,11}',str(q))};known=list(asked.items())[:1500]
        for i in range(0,len(known),200):
            got=lengths(dict(known[i:i+200]))
            if got:editor('/api/cloud/fichas',key,{'day':today.isoformat(),'items':[],'min':got});long+=sum(x['m']>0 for x in got);aged+=sum(x.get('e',-1)>=0 for x in got)
    except Rest as e:rest='rest: '+str(e);todo=[]
    for i in range(0,len(todo),BATCH):
        part=todo[i:i+BATCH]
        try:out=look(part,limits=limits)
        except Rest as e:rest='rest: '+str(e);break
        items=[{'id':r['id'],'t':r['title'],**({'sure':short(out[r['id']][0])} if out[r['id']][0] else {}),**({'doubt':[short(c) for c in out[r['id']][1]]} if out[r['id']][1] else {})} for r in part if r['id'] in out]
        if items:editor('/api/cloud/fichas',key,{'day':today.isoformat(),'items':items});done+=len(items);sure+=sum('sure' in x for x in items);doubt+=sum('doubt' in x for x in items)
    syn=synopses(rows,meta());editor('/api/cloud/fichas',key,{'day':today.isoformat(),'items':[],'all':every,'syn':syn})
    say('looked',done,'of',len(todo),'sure',sure,'doubt',doubt,'episode 0',sum(map(zero,rows)),'with synopsis',len(syn),'lengths',long,'ages',aged,rest,'second search rested: '+limits['search'] if limits.get('search') else '');return done
if __name__=='__main__':
    try:run(os.environ['ZZ_EDITOR_CLOUD_KEY'],datetime.datetime.now(datetime.timezone.utc).date())
    except Exception as e:sys.exit('failed: '+type(e).__name__+(' '+str(e.code) if isinstance(e,urllib.error.HTTPError) else ''))  # never the text: it could carry a title
