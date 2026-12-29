"""29/12/2026: freno al publicar apps, con un GitHub de mentira. Sin red."""
import json,os,sys,time
os.environ['DB_URL']='x'
from datetime import datetime,timedelta,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import publish_app as p,repartir as r
time.sleep=lambda s:None
assert [r.decide(*x) for x in [(1,0,9,0),(.4,1,0,9),(.4,7,0,1),(.4,7,0,2),(.4,7,1,5),(.4,25,1,0),(.4,1,2,0),(.4,99,2,9)]]==['abierta','esperar','esperar','abrir','esperar','abrir','parar','parar']
NOW=datetime(2026,12,30,12,tzinfo=timezone.utc);iso=lambda h:(NOW-timedelta(hours=h)).strftime('%Y-%m-%dT%H:%M:%SZ')
class Hub:
    def __init__(s,share=.4,hours=7,olds=(318,319),**extra):
        s.n=0;s.rel={p.TAG:{},p.BACKUP:{}};s.issues=[];s.flows=[];s.broken=False
        apk=b'apk-320';s.put(p.TAG,'ZZAnimeTV.apk',apk);s.put(p.TAG,'update.json',json.dumps({'versionCode':320,'sha256':r.p.hashlib.sha256(apk).hexdigest(),'notes':'Nueva','rollout':share,'rolloutAt':iso(hours),**extra}).encode());s.put(p.TAG,'ZZAnimeMobile.apk',b'otra')
        for c in olds:
            a=b'apk-%d'%c;s.put(p.BACKUP,f'tv-{c}.apk',a);s.put(p.BACKUP,f'tv-{c}.json',json.dumps({'versionCode':c,'sha256':r.p.hashlib.sha256(a).hexdigest(),'notes':'v%d'%c,'rollout':.4,'rolloutAt':'x'}).encode())
    def put(s,tag,name,data):s.n+=1;s.rel[tag][name]=(s.n,data)
    def api(s,path,*a):
        if '/issues' in path:return [{'title':t} for t in s.issues]
        return {'assets':[{'name':n,'id':i,'size':len(d)} for n,(i,d) in s.rel[path.rsplit('/',1)[1]].items()]}
    def run(s,*a,**k):
        a=[str(x) for x in a]
        if a[0]=='psql':assert "kind='tv'" in a[-1] and "='320'" in a[-1];return '3\n'
        if a[1:3]==['release','download']:
            n=a[a.index('--pattern')+1];(Path(a[a.index('--dir')+1])/n).write_bytes(s.rel[a[3]][n][1]);return ''
        if a[1:3]==['release','upload']:
            for f in a[a.index('--clobber')+1:]:s.put(a[3],Path(f).name,Path(f).read_bytes())
            return ''
        if 'DELETE' in a:i=int(a[-1].rsplit('/',1)[1]);t=s.rel[p.TAG];t.pop(next(n for n,(j,_) in t.items() if j==i));return ''
        if 'PATCH' in a:
            i=int(next(x for x in a if '/assets/' in x).rsplit('/',1)[1]);t=s.rel[p.TAG];old=next(n for n,(j,_) in t.items() if j==i);t[json.loads(Path(a[-1]).read_text())['name']]=t.pop(old);return ''
        if a[1]=='issue':s.issues.append(a[a.index('--title')+1]);return ''
        if a[1]=='workflow':s.flows.append(a[3]);return ''
        raise AssertionError(a)
    def man(s):return json.loads(s.rel[p.TAG]['update.json'][1])
def go(h,crashes=0,order=''):
    p.api,p.run=h.api,h.run;r.crash_count=lambda k,c:crashes if type(crashes) is int else (_ for _ in ()).throw(OSError('red'));return r.one('tv',order,NOW,{'tv':{'code':320,'result':'bien'}})
h=Hub();assert go(h)=='abrir';m=h.man();assert m['versionCode']==320 and 'rollout' not in m and 'rolloutAt' not in m and m['notes']=='Nueva' and h.rel[p.TAG]['ZZAnimeTV.apk'][1]==b'apk-320' and h.flows==['gitlab-mirror.yml'] and go(h)=='abierta'
h=Hub(hours=2);b=dict(h.rel[p.TAG]);assert go(h)=='esperar' and h.rel[p.TAG]==b
h=Hub(hours=1);assert go(h,3)=='parar';m=h.man();assert m['versionCode']==319 and m['stopped']==320 and 'rollout' not in m and h.rel[p.TAG]['ZZAnimeTV.apk'][1]==b'apk-319' and h.rel[p.TAG]['ZZAnimeMobile.apk'][1]==b'otra' and h.issues==['TV 320: parada sola por cierres']
assert go(h,3)=='abierta' and go(h,3,'parar')=='abierta' and len(h.issues)==1
assert not [n for n in h.rel[p.TAG] if n.endswith('.pending')]
h=Hub(olds=());assert go(h,2)=='parar' and h.man()['rollout']==0 and h.man()['versionCode']==320 and go(h,2)=='parada'
h=Hub(share=1);assert go(h,0,'parar')=='parar' and h.man()['versionCode']==319
h=Hub(hours=1);assert go(h,0,'abrir')=='abrir' and 'rollout' not in h.man()
h=Hub(hours=99);b=dict(h.rel[p.TAG])
try:go(h,'red');raise SystemExit('debía fallar')
except OSError:assert h.rel[p.TAG]==b,'a ciegas no se toca nada'
h=Hub();h.rel[p.BACKUP]['tv-319.apk']=(99,b'rota');b=dict(h.rel[p.TAG])
try:go(h,5);raise SystemExit('debía fallar')
except RuntimeError:assert h.rel[p.TAG]==b,'una copia estropeada no se pone'
h=Hub();real=h.run
def cruza(*a,**k):
    x=real(*a,**k)
    if a[1:3]==('release','download') and 'update.json' in map(str,a):h.put(p.TAG,'update.json',b'{"versionCode":321}')
    return x
h.run=cruza
try:go(h);raise SystemExit('debía fallar')
except RuntimeError:assert h.man()['versionCode']==321,'si se publica otra a la vez, manda la nueva'
# 30/12/2026: el probador de aparatos simulados
assert [r.decide(*x) for x in [(.4,7,0,2,'bien'),(.4,7,0,2,''),(.4,7,0,2,'no'),(.4,25,0,0,''),(.4,1,0,0,'mal'),(1,1,0,0,'mal')]]==['abrir','esperar','esperar','abrir','parar','abierta']
def con(h,x,crashes=0):p.api,p.run=h.api,h.run;r.crash_count=lambda k,c:crashes;codes={};return r.one('tv','',NOW,x,codes),codes
bien={'tv':{'code':320,'result':'bien'}};mal={'tv':{'code':320,'result':'mal'}};otra={'tv':{'code':319,'result':'mal'}}
assert con(Hub(),bien)==('abrir',{'tv':320}) and con(Hub(),{})[0]=='esperar' and con(Hub(),otra)[0]=='esperar' and con(Hub(share=1),mal)==('abierta',{'tv':320})
h=Hub(hours=1);assert con(h,mal)[0]=='parar' and h.man()['versionCode']==319 and h.issues==[]
class Tester:
    def __init__(s,ago=None):s.runs=[{'created_at':iso(ago)}] if ago is not None else [];s.asked=[]
    def api(s,path):return {'workflow_runs':s.runs}
    def run(s,*a):s.asked.append(a[3]);return ''
def pide(x,ago=None):t=Tester(ago);p.api,p.run=t.api,t.run;y=r.ask_tester(x,{'tv':320},NOW);assert y==bool(t.asked);return y
assert pide({}) and pide(otra) and pide({},2) and pide({'tv':{'code':320,'result':'no','tries':2}})
assert not pide({},1) and not pide(bien) and not pide(mal) and not pide({'tv':{'code':320,'result':'no','tries':3}})
def roto(*a):raise OSError('red')
p.run=roto;assert r.tests()=={};p.run=lambda *a:'{"schema":1,"tv":{}}';assert r.tests()['tv']=={};p.run=lambda *a:'{"schema":2}';assert r.tests()=={}
print('repartir apps: abre, espera, para y no decide a ciegas OK')
