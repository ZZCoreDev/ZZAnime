"""Next chapters and coming premieres of Japanese anime (Robin, 28/12/2026: «Sí, cámbialo»).

Source: TVmaze (https://www.tvmaze.com/api), licensed CC BY-SA: it may be copied and kept, naming TVmaze with a link. The
result keeps that licence. Wikidata (CC0) says which AniList number each show has. No account, no key, no data of ours
travels. One request for the calendar and one per show, below TVmaze's limit (20 every 10 seconds).
Every device matches the names with its own catalogue; nothing here says which series we have.
Usage: premieres.py --out premieres.json
"""
import argparse,datetime,json,re,time,unicodedata,urllib.error,urllib.parse,urllib.request

API='https://api.tvmaze.com'
AGENT='anime-calendar/1.0'
DAYS=200          # how far ahead
PAUSE=.6          # between requests
IMAGE=re.compile(r'https://static\.tvmaze\.com/uploads/images/[a-z_]+/\d+/\d+\.(?:jpg|png)')
PAGE=re.compile(r'https://www\.tvmaze\.com/shows/\d+/[a-z0-9-]+')
GENRES={'Action':'Acción','Adventure':'Aventura','Comedy':'Comedia','Crime':'Crimen','Drama':'Drama','Family':'Familiar','Fantasy':'Fantasía','History':'Histórico',
        'Horror':'Terror','Medical':'Medicina','Music':'Música','Mystery':'Misterio','Romance':'Romance','Science-Fiction':'Ciencia ficción','Sports':'Deportes',
        'Supernatural':'Sobrenatural','Thriller':'Suspense','War':'Guerra','Western':'Oeste','Food':'Cocina','Legal':'Leyes'}

def get(url,body=None,limit=30_000_000,opener=urllib.request.urlopen,wait=time.sleep):
    for turn in range(3):
        try:
            with opener(urllib.request.Request(url,data=body,headers={'User-Agent':AGENT,'Accept':'application/json'}),timeout=60) as r:
                raw=r.read(limit+1)
                if len(raw)>limit:raise ValueError('too long')
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            if e.code not in (429,500,502,503,504) or turn==2:raise
            wait(12*(turn+1))

def normal(t):
    t=''.join(c for c in unicodedata.normalize('NFD',str(t or '')) if not '\u0300'<=c<='\u036f').lower()
    return re.sub(r'[^a-z0-9]+',' ',t).strip()

def choose(calendar,today):
    """show id -> its next dated chapter. Only Japanese anime, only real numbered chapters."""
    last=(datetime.date.fromisoformat(today)+datetime.timedelta(DAYS)).isoformat();out={}
    for e in calendar:
        show=(e.get('_embedded') or {}).get('show') or {};date=e.get('airdate') or ''
        if 'Anime' not in (show.get('genres') or []) or 'Adult' in show['genres'] or show.get('language')!='Japanese' or e.get('type')!='regular':continue
        if not isinstance(e.get('number'),int) or not isinstance(e.get('season'),int) or not re.fullmatch(r'\d{4}-\d\d-\d\d',date) or not today<=date<=last:continue
        now=out.get(show['id'])
        if now is None or (date,e['season'],e['number'])<(now[0]['airdate'],now[0]['season'],now[0]['number']):out[show['id']]=(e,show)
    return out

def names(show,akas):
    seen={};title=str(show.get('name') or '').strip()
    for n in [title]+[str(a.get('name') or '').strip() for a in akas if isinstance(a,dict)]:
        k=normal(n)
        if len(k)>=2 and k not in seen and len(n)<=160:seen[k]=n
    return list(seen.values())[:12]

def row(episode,show,akas,seasons,anilist):
    """What the devices need; None when something essential is missing."""
    all_names=names(show,akas);season=episode['season'];date=episode['airdate']
    if not all_names:return None
    start=next((s.get('premiereDate') for s in seasons if isinstance(s,dict) and s.get('number')==season),None)
    if not re.fullmatch(r'\d{4}-\d\d-\d\d',start or ''):start=date if episode['number']==1 else show.get('premiered') if season==1 else None
    image=((show.get('image') or {}).get('medium')) or '';page=show.get('url') or ''
    # TVmaze numbers some series by year (season 2027): that is not a season to show.
    first=episode['number']==1
    out={'id':show['id'],'names':all_names,'season':season if season<100 else 0,'chapter':episode['number'],'date':date,'first':first,
         'year':int(start[:4]) if start else 0,'image':image if IMAGE.fullmatch(image) else '','genres':[GENRES[g] for g in show.get('genres') or [] if g in GENRES][:3],
         'page':page if PAGE.fullmatch(page) else '','anilist':sorted(anilist)[:12]}
    stamp=episode.get('airstamp') or ''
    # Some channels only give the day; then there is no hour to convert.
    if episode.get('airtime') and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00',stamp):out['at']=int(datetime.datetime.fromisoformat(stamp).timestamp())
    return out

def wikidata(ids,ask=get):
    if not ids:return {}
    q='SELECT ?m ?a WHERE{VALUES ?m{%s} ?i wdt:P8600 ?m; wdt:P8729 ?a.}'%' '.join('"%d"'%i for i in sorted(ids))
    out={}
    for b in ask('https://query.wikidata.org/sparql?format=json',urllib.parse.urlencode({'query':q}).encode())['results']['bindings']:
        m,a=b['m']['value'],b['a']['value']
        if m.isdigit() and a.isdigit():out.setdefault(int(m),set()).add(int(a))
    return out

def build(today,ask=get,wait=time.sleep):
    chosen=choose(ask(API+'/schedule/full'),today)
    try:numbers=wikidata(set(chosen),ask)
    except Exception as e:print('Wikidata did not answer:',type(e).__name__);numbers={}
    rows=[];failed=0
    for sid,(episode,show) in sorted(chosen.items(),key=lambda x:(x[1][0]['airdate'],x[0])):
        wait(PAUSE)
        try:extra=(ask('%s/shows/%d?embed[]=akas&embed[]=seasons'%(API,sid)).get('_embedded') or {})
        except Exception:extra={};failed+=1
        r=row(episode,show,extra.get('akas') or [],extra.get('seasons') or [],numbers.get(sid,()))
        if r:rows.append(r)
    if len(rows)<15 or failed>len(chosen)//3:raise SystemExit('too little: %d shows, %d failed; the previous file stays'%(len(rows),failed))
    return {'schema':1,'source':'TVmaze','license':'CC BY-SA 4.0','url':'https://www.tvmaze.com','day':today,'shows':rows}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);a=p.parse_args()
    d=build(datetime.datetime.now(datetime.timezone.utc).date().isoformat())
    with open(a.out,'w',encoding='utf8') as f:json.dump(d,f,ensure_ascii=False,separators=(',',':'))
    print(len(d['shows']),'shows ·',sum(r['first'] for r in d['shows']),'premieres ·',sum(bool(r['anilist']) for r in d['shows']),'with number ·',sum(bool(r['image']) for r in d['shows']),'with cover')
