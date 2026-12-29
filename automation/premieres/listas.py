"""What changes in the catalogue by itself (Robin, 29/12/2026: «prepara todas»): series that have finished and series that are new.
The catalogue travels inside the web and the apps, so without this a series stayed «En emisión» for ever and a new one could not be
found by searching. Same source and licence as premieres.py: TVmaze (CC BY-SA), plus Wikidata (CC0) for the numbers.
In doubt nothing is said: a series without a sure match stays as it was. A new address that is only another name of a series we
already have is never listed twice.
Usage: listas.py --accepted new-series.json --before listas.json --out listas.json
"""
import argparse,datetime,hashlib,json,re,time,urllib.parse
from pathlib import Path
from premieres import API,GENRES,IMAGE,PAGE,PAUSE,get,normal,wikidata
HERE=Path(__file__).resolve().parent
SLUGS={'Action':'accion','Adventure':'aventura','Comedy':'comedia','Drama':'drama','Fantasy':'fantasia','History':'historico','Horror':'terror','Music':'musica','Mystery':'misterio',
       'Romance':'romance','Science-Fiction':'sci-fi','Sports':'deportes','Supernatural':'sobrenatural','Thriller':'thriller','Crime':'policial','War':'militar'}
ASIA={'Japanese','Chinese','Korean'}
TAIL=re.compile(r' (?:(?:season|temporada|part|parte|cour) \d+|\d+(?:st|nd|rd|th) season|ii|iii|iv|v|vi|[2-9])$')
SLUG=re.compile(r'https://jkanime\.net/([a-z0-9-]{2,120})/')
QUIET=21          # days without a chapter before a season is over (New Year breaks are shorter)
AGAIN=45          # days a finished series is still looked at, in case it was only resting
key=lambda url:hashlib.sha256(url.encode()).hexdigest()
def plain(title):
    t=normal(title)
    for _ in range(3):t=TAIL.sub('',t)
    return t
def day(text):return text if re.fullmatch(r'\d{4}-\d\d-\d\d',text or '') else ''
def far(a,b):return (datetime.date.fromisoformat(b)-datetime.date.fromisoformat(a)).days
def called(show,akas):return [n for n in dict.fromkeys(str(x or '').strip() for x in [show.get('name')]+[a.get('name') for a in akas if isinstance(a,dict)]) if normal(n)]
def same(title,names):
    """The show has exactly this name, or a longer one that starts with it when it is long enough to be sure."""
    mine={normal(title),plain(title)}-{''};theirs={normal(n) for n in names}|{plain(n) for n in names}
    if mine&theirs:return True
    t=normal(title);return len(t.split())>=3 and len(t)>=14 and any(n.startswith(t+' ') for n in theirs)
def seasons(show,today):
    rows=[s for s in (show.get('_embedded') or {}).get('seasons') or [] if isinstance(s,dict) and day(s.get('premiereDate')) and s['premiereDate']<=today]
    return sorted(rows,key=lambda s:s['premiereDate'])
def over(show,today):
    """True finished, False still on, None when the source does not say."""
    rows=seasons(show,today);end=day(rows[-1].get('endDate')) if rows else '';coming=day(((show.get('_embedded') or {}).get('nextepisode') or {}).get('airdate'))
    if coming and far(today,coming)<=30:return False
    if not end:return None
    last=rows[-1];before=day(rows[-2].get('endDate')) if len(rows)>1 else ''
    endless=(last.get('number') or 0)>=1900 or far(last['premiereDate'],end)>200 or bool(before) and far(before,last['premiereDate'])<30
    if endless or far(rows[0]['premiereDate'],today)>3650:return True if show.get('status')=='Ended' else None  # One Piece rests for months
    return far(end,today)>QUIET
def ours(show,year,today):
    """The season on the air is the one we have: ours began the same year, or it is one of those that never stop."""
    rows=seasons(show,today)
    return bool(rows) and (not year or any(int(s['premiereDate'][:4])==year for s in rows[-3:]) or int(rows[0]['premiereDate'][:4])<=year<=int(rows[-1]['premiereDate'][:4]))
def find(title,ask,wait):
    """The TVmaze show of a title: the only Asian animation with that name."""
    wait(PAUSE);found=[]
    for r in ask(API+'/search/shows?'+urllib.parse.urlencode({'q':plain(title) or title})):
        s=r.get('show') or {}
        if s.get('language') in ASIA and s.get('type')=='Animation':found.append(s['id'])
    for sid in found[:3]:
        show=load(sid,ask,wait)
        if same(title,called(show,(show.get('_embedded') or {}).get('akas') or [])):return show
    return None
def load(sid,ask,wait):wait(PAUSE);return ask('%s/shows/%d?embed[]=akas&embed[]=seasons&embed[]=nextepisode'%(API,int(sid)))
def fresh(url,title,show,today):
    """The row of a new series for the web and the apps."""
    rows=seasons(show,today);last=rows[-1] if rows else {};image=((last.get('image') or show.get('image') or {}).get('medium')) or ((show.get('image') or {}).get('medium')) or '';done=over(show,today)
    names=[n for n in called(show,(show.get('_embedded') or {}).get('akas') or []) if len(n)<=120 and normal(n)!=normal(title) and len(normal(n))>=2][:8]
    return {'slug':SLUG.fullmatch(url)[1],'title':title[:200],'names':names,'genres':[SLUGS[g] for g in show.get('genres') or [] if g in SLUGS][:6],'status':'finished' if done else 'currently' if done is False else '',
            'year':int(last['premiereDate'][:4]) if last else 0,'image':image if IMAGE.fullmatch(image) else '','page':show['url'] if PAGE.fullmatch(show.get('url') or '') else ''}
def saga(url,show,catalogue):
    """30/12/2026: ours that are other seasons of this same show: exactly one of its names (without the season) and the year of
    one of its seasons. Never by a title that only looks alike."""
    names=called(show,(show.get('_embedded') or {}).get('akas') or []);theirs={normal(n) for n in names}|{plain(n) for n in names}
    years={int(s['premiereDate'][:4]) for s in (show.get('_embedded') or {}).get('seasons') or [] if isinstance(s,dict) and day(s.get('premiereDate'))}
    found={u:(y,t) for t,y,u in catalogue if u!=url and SLUG.fullmatch(u or '') and {normal(t),plain(t)}&theirs-{''} and y in years}
    return [SLUG.fullmatch(u)[1] for u in sorted(found,key=lambda u:found[u])][:20]
def follows(title,show,today):
    """It says itself that it is a continuation, or its show already had another season."""
    return plain(title)!=normal(title) or len({s['premiereDate'][:4] for s in seasons(show,today)})>1
def build(today,airing,accepted,catalogue,before,ask=get,wait=time.sleep):
    """airing: [url,title,year,anilist]; catalogue: every [title,year,url] we have, to know what is not new."""
    shows=dict((before or {}).get('shows') or {});ended=dict((before or {}).get('ended') or {});failed=asked=0
    have={}
    for t,y,_ in catalogue:have.setdefault(normal(t),set()).add(y or 0)
    left=[r for r in airing if key(r[0]) not in ended or far(ended[key(r[0])],today)<=AGAIN]
    try:
        numbers=wikidata_of([r[3] for r in left if r[3] and key(r[0])[:16] not in shows],ask)
        for r in left:
            if r[3] in numbers:shows.setdefault(key(r[0])[:16],numbers[r[3]])
    except Exception as e:print('Wikidata did not answer:',type(e).__name__)
    def show_of(url,title):
        k=key(url)[:16]
        if shows.get(k)==0 and int(today[-2:])%7:return None  # not found: looked for again some days, not all
        show=load(shows[k],ask,wait) if shows.get(k) else find(title,ask,wait);shows[k]=show['id'] if show else 0;return show
    for url,title,year,_ in left:
        asked+=1
        try:
            show=show_of(url,title)
            done=over(show,today) if show and ours(show,year,today) else None
            if done:ended.setdefault(key(url),today)
            elif done is False:ended.pop(key(url),None)
        except Exception as e:failed+=1;print('not answered:',type(e).__name__)
    news=[];doubt=[];loose=[];old={r['slug']:r for r in (before or {}).get('news') or []}
    for url,row in sorted(accepted.items()):
        m=SLUG.fullmatch(url);title=str(row.get('title') or '').strip()
        if not m or not title:continue
        asked+=1
        try:
            show=show_of(url,title)
            if not show or 'Adult' in (show.get('genres') or []):doubt.append(m[1]);continue
            made=fresh(url,title,show,today);twins=[have[normal(n)] for n in called(show,(show.get('_embedded') or {}).get('akas') or [])+[title] if normal(n) in have]
            if any(not made['year'] or 0 in years or made['year'] in years for years in twins):doubt.append(m[1]);continue  # another name of one we have
            made['saga']=saga(url,show,catalogue)
            if not made['saga'] and follows(title,show,today):loose.append(m[1])
            news.append(made)
        except Exception as e:
            failed+=1;print('not answered:',type(e).__name__)
            if m[1] in old:news.append(old[m[1]])
    if asked and failed>max(3,asked//3):raise SystemExit('too many failures: %d of %d; the previous file stays'%(failed,asked))
    print(len(left),'on the air ·',len(ended),'finished ·',len(news),'new ·',sum(bool(r.get('saga')) for r in news),'in a saga ·',len(doubt),'left out ·',failed,'failed')
    return {'schema':1,'source':'TVmaze','license':'CC BY-SA 4.0','url':'https://www.tvmaze.com','day':today,'ended':ended,'news':news,'loose':loose,'shows':shows}
def wikidata_of(anilist,ask):
    """AniList number -> TVmaze show, only when there is a single one."""
    if not anilist:return {}
    q='SELECT ?a ?m WHERE{VALUES ?a{%s} ?i wdt:P8729 ?a; wdt:P8600 ?m.}'%' '.join('"%d"'%i for i in sorted(set(anilist)));out={}
    for b in ask('https://query.wikidata.org/sparql?format=json',urllib.parse.urlencode({'query':q}).encode())['results']['bindings']:
        a,m=b['a']['value'],b['m']['value']
        if a.isdigit() and m.isdigit():out.setdefault(int(a),set()).add(int(m))
    return {a:next(iter(m)) for a,m in out.items() if len(m)==1}
def read(path):
    try:return json.loads(Path(path).read_text(encoding='utf8'))
    except (OSError,ValueError,TypeError):return {}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--accepted');p.add_argument('--before');p.add_argument('--out',required=True);a=p.parse_args()
    catalogue=[(r['title'],r.get('year'),r['url']) for r in json.loads((HERE.parent/'hourly/catalogue.json').read_text(encoding='utf8'))]
    d=build(datetime.datetime.now(datetime.timezone.utc).date().isoformat(),read(HERE/'airing.json').get('items') or [],read(a.accepted).get('accepted') or {},catalogue,read(a.before))
    Path(a.out).write_text(json.dumps(d,ensure_ascii=False,separators=(',',':')),encoding='utf8')
