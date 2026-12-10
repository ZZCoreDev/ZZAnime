"""Pruebas sin red de otras_semanal.py (páginas falsas)."""
import json,os,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import otras_semanal as o

P='https://jkanime.net/serie-buena/';Q='https://jkanime.net/otra-serie/'
CAT={P:{'url':P,'title':'Serie Buena','year':2010},Q:{'url':Q,'title':'Otra Serie','year':2001}}
STATE={'episodes':{P+'1/':{}},'listings':{P:{'complete':True,'title':'Serie Buena','episodes':[P+'1/',P+'2/',P+'3/']},
       Q:{'complete':True,'title':'Otra Serie','episodes':[Q+'1/']}}}
COV={'series':[{'series':P,'missing':[P+'2/',P+'3/',P+'9/']},{'series':Q,'missing':[Q+'1/']}]}
VOE='https://voe.sx/e/abcdef123456';FM='https://filemoon.sx/e/abcdef123456';MP4='https://www.mp4upload.com/embed-abcdef123456.html'
PAGES={
 'https://animeav1.com/catalogo?search=Serie%20Buena':'title:"Serie Buena",synopsis:"x",slug:"serie-buena"},{title:"Serie Buena 2",synopsis:"y",slug:"serie-buena-2"',
 'https://animeav1.com/media/serie-buena':'media:{id:1,categoryId:2,title:"Serie Buena",startDate:"2010-01-01",episodes:[{number:1},{number:2}]',
 'https://animeav1.com/media/serie-buena/2':'embeds:{SUB:[{server:"a",url:"%s"},{server:"b",url:"https://evil.example/e/x"}],DUB:[]},downloads:'%FM,
 FM:'ok',
 'https://tioanime.com/directorio?q=Serie%20Buena':'<a href="/anime/serie-buena-tio"><h3 class="t">Serie Buena</h3>',
 'https://tioanime.com/anime/serie-buena-tio':'<h1 class="title">Serie Buena</h1><span class="year">2010</span><script>var episodes = [1,2,3];</script>',
 'https://tioanime.com/ver/serie-buena-tio-3':'var videos = [["Mp4","%s"],["Voe","https://voe.sx/e/zzzzzz999999"]];'%MP4,
 MP4:'ok','https://voe.sx/e/zzzzzz999999':'This file was deleted',
 # Otra Serie: same title but another year -> aside, never matched.
 'https://animeav1.com/catalogo?search=Otra%20Serie':'title:"Otra Serie",synopsis:"x",slug:"otra-serie"',
 'https://animeav1.com/media/otra-serie':'media:{id:1,categoryId:2,title:"Otra Serie",startDate:"2019-01-01",episodes:[{number:1}]',
 'https://tioanime.com/directorio?q=Otra%20Serie':'',
}
class FakeNet(o.Net):
    def __init__(self,pages,budget=1000,stop=()):
        self.t=0;super().__init__(budget,clock=lambda:self.t,sleep=self.go);self.pages=pages;self.asked=[];self.stop=stop
    def go(self,s):self.t+=s
    def fetch(self,url,data=None):
        self.asked.append(url);self.t+=0.1
        if url in self.stop:return 429,''
        return (200,self.pages[url]) if url in self.pages else (404,'')

def test_targets_only_listed_and_missing():
    t=o.targets(COV,STATE,CAT)
    assert t=={P:[P+'2/',P+'3/'],Q:[Q+'1/']},t  # 9 is not listed now; 1 is already stored

def test_round_finds_same_title_and_year_only():
    net=FakeNet(PAGES);prog={}
    found,listings=o.round_(net,COV,STATE,CAT,prog,1_800_000_000)
    assert sorted(found)==[P+'2/',P+'3/'],found
    e2=found[P+'2/'];assert e2['source']=='animeav1.com' and e2['providers']==[{'name':'Filemoon','family':'filemoon','links':[FM],'source':'animeav1.com'}]  # 10/12: VOE ya no se recoge
    e3=found[P+'3/'];assert e3['source']=='tioanime.com' and [p['links'] for p in e3['providers']]==[[MP4]]  # dead VOE dropped
    assert list(listings)==[P] and Q not in found and 'aparte' in prog['series'][Q]['note']
    assert 'https://evil.example/e/x' not in net.asked  # unknown hosts never read
    assert prog['lastFound']==2 and prog['stopped']==''
    # pacing: source requests at least 2 s apart
    # second round the same day finds nothing new to ask: each series waits 7 days
    net2=FakeNet(PAGES);f2,_=o.round_(net2,COV,STATE,CAT,prog,1_800_000_000+3600)
    assert f2=={} and net2.asked==[]

def test_stop_on_429_keeps_progress():
    net=FakeNet(PAGES,stop={'https://tioanime.com/directorio?q=Serie%20Buena'});prog={}
    found,_=o.round_(net,COV,STATE,CAT,prog,1_800_000_000)
    assert 'parar' in prog['stopped'] and found=={} and P not in prog['series']
    assert net.asked[-1]=='https://tioanime.com/directorio?q=Serie%20Buena'  # nothing after the stop

def test_pacing_two_seconds():
    net=FakeNet(PAGES);times=[]
    real=net.fetch
    def spy(url,data=None):
        if 'animeav1.com' in url or 'tioanime.com' in url:times.append(net.t)
        return real(url,data)
    net.fetch=spy;o.round_(net,COV,STATE,CAT,{},1_800_000_000)
    assert all(b-a>=2 for a,b in zip(times,times[1:])),times

def test_links_strict():
    got=o.links(['https://mp4upload.com/embed-abcdef123456.html','https://voe.sx/e/abc','https://voe.sx/e/abcdef123456?x=1',
                 'https://mega.nz/embed/AbCd1234#'+'k'*43,'http://voe.sx/e/abcdef123456','https://bysekoze.com/e/p91f4h1r6jy4'])
    assert [x['url'] for x in got]==[MP4,'https://mega.nz/embed/AbCd1234#'+'k'*43,'https://bysekoze.com/e/p91f4h1r6jy4'],got

def test_main_once_a_day_and_batch():
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'state';f.mkdir();(f/'otras-semanal.json').write_text(json.dumps({'lastRun':o.iso(__import__('time').time()-3600)}))
        os.environ['ZZ_DATA']=str(f);o.main([])  # returns early: already looked today
    raw=o.batch({P+'2/':{'episode':P+'2/'}},{P:STATE['listings'][P]});b=json.loads(raw)
    assert b['schema']==1 and b['proof']['allTwoPlayed'] is True and list(b['state']['episodes'])==[P+'2/']

def test_solo_servidores_que_la_app_admite():
    # 10/12: VOE solo entra por el canal VOE de JK; la app no lo aprueba aquí
    assert o.links(['https://voe.sx/e/abcdef123456'])==[]

if __name__=='__main__':
    n=0
    for k,v in list(globals().items()):
        if k.startswith('test_'):v();n+=1
    print('otras_semanal: correcto (%d pruebas)'%n)
