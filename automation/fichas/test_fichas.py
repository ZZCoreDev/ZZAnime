import datetime,unittest,urllib.parse
import fichas as f
DAY=datetime.date(2026,12,29)
def item(names,kind,year,genres=(),about='x'):
    t=lambda v:{'mainsnak':{'datavalue':{'value':v}}}
    return {'labels':{'es':{'value':names[0]}},'aliases':{'en':[{'value':n} for n in names[1:]]},'descriptions':{'es':{'value':about}},'claims':{'P31':[t({'id':kind})],'P136':[t({'id':g}) for g in genres],**({'P577':[t({'time':'+%d-01-01T00:00:00Z'%year,'precision':9})]} if year else {})}}
ITEMS={'Q1':item(['Ratatouille'],'Q29168811',2007,['Q90']),'Q2':item(['Ratatouille'],'Q11424',1999),'Q3':item(['Evolution'],'Q11424',2015),'Q4':item(['Evolution'],'Q11424',2021),'Q5':item(['El Gran Viaje','The Trip'],'Q29168811',2010),'Q6':item(['Cosas'],'Q29168811',2010,['Q91'])}
GENRES={'Q90':{'labels':{'en':{'value':'comedy film'}}},'Q91':{'labels':{'en':{'value':'hentai'}}}}
def source(url,body=None,busy=()):
    if body:
        q=urllib.parse.parse_qs(body.decode())['query'][0];return {'results':{'bindings':[{'t':{'value':n},'i':{'value':'http://x/'+k}} for k,e in ITEMS.items() for n in [e['labels']['es']['value']] if '"'+n+'"@es' in q]}}
    p=urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    if p['action']==['wbsearchentities']:return {'error':{'code':'maxlag'}} if p['search'][0] in busy else {'search':[{'id':'Q5'}] if 'viaje' in p['search'][0].lower() else []}
    return {'entities':{i:{**ITEMS,**GENRES}[i] for i in p['ids'][0].split('|')}}
quiet=lambda s:None
row=lambda i,t,y=0,k='movie':{'id':i,'title':t,'kind':k,'year':y}
class T(unittest.TestCase):
    def test_sure_doubt_and_nothing(self):
        o=f.look([row('a','Ratatouille',2007),row('b','Evolution'),row('c','GRAN viaje EL'),row('d','Nada de nada'),row('e','Cosas')],source,quiet)
        self.assertEqual((o['a'][0]['q'],o['a'][0]['year'],o['a'][0]['genres']),('Q1',2007,['comedia']));self.assertEqual((o['b'][0],[c['q'] for c in o['b'][1]]),(None,['Q4','Q3']))
        self.assertIsNone(o['c'][0]);self.assertEqual([c['q'] for c in o['c'][1]],['Q5']);self.assertEqual(o['d'],(None,[]));self.assertEqual(o['e'],(None,[]),'adult genres never')
    def test_year_and_kind_must_agree(self):
        self.assertEqual(f.look([row('a','Ratatouille',1950)],source,quiet)['a'],(None,[]));self.assertEqual(f.look([row('a','Ratatouille',2007,'series')],source,quiet)['a'],(None,[]))
    def test_numbers_are_not_mixed(self):self.assertEqual((f.alike('Shrek 2',['Shrek 3']),f.alike('Shrek 2',['Shrek']),f.alike('Shrek 2 (Latino)',['shrek 2'])),(0,0,2))
    def test_busy_source_keeps_what_it_has(self):
        o=f.look([row('a','Ratatouille',2007),row('x','Otra cosa'),row('y','Mas cosas')],lambda u,b=None:source(u,b,['Otra cosa']),quiet);self.assertEqual(list(o),['a'])
    def test_after_a_rest_only_the_exact_search_goes_on(self):
        asked=[];limits={}
        def src(u,b=None):
            if b is None and 'wbsearch' in u:asked.append(u);raise f.Rest('429')
            return source(u,b)
        a=f.look([row('x','Otra cosa'),row('y','Mas cosas'),row('a','Ratatouille',2007)],src,quiet,limits);b=f.look([row('z','Cosa'),row('b','Evolution')],src,quiet,limits)
        self.assertEqual((list(a),list(b),len(asked),limits),(['a'],['b'],1,{'search':'429'}))
    def test_busy_for_a_while_rests_and_goes_on(self):
        for code in f.BUSY:
            n=[0];w=[];limits={}
            def src(u,b=None):
                if b is None and 'wbsearch' in u:
                    n[0]+=1
                    if n[0]<=2*(6 if code=='maxlag' else 1):return {'error':{'code':code}}
                return source(u,b)
            o=f.look([row('c','GRAN viaje EL'),row('y','Mas cosas')],src,w.append,limits);self.assertEqual((list(o),w.count(300),limits),(['c','y'],2,{'rests':2}))
        w=[];limits={};o=f.look([row('a','Ratatouille',2007),row('x','Otra cosa'),row('y','Mas cosas')],lambda u,b=None:source(u,b,['Otra cosa','Mas cosas']),w.append,limits)
        self.assertEqual((list(o),w.count(300),limits),(['a'],f.RESTS,{'rests':f.RESTS,'search':'maxlag'}),'it does not insist for ever')
    def test_behind_copies_are_waited_for(self):
        n=[0];w=[]
        def slow(u,b=None):
            if b is None and n[0]<3:n[0]+=1;return {'error':{'code':'maxlag'}}
            return source(u,b)
        self.assertEqual(f.look([row('a','Ratatouille',2007)],slow,w.append)['a'][0]['q'],'Q1');self.assertEqual([x for x in w if x>=20],[20,40,60])
    def test_pick(self):
        full={'minutes':90,'year':2000,'genres':['drama'],'aliases':['x']};r=lambda i,t,b={},**k:{'id':i,'body':{'title':t,'kind':'movie',**b},**k}
        rows=[r('1','Uno'),r('2','Dos',full),r('3','Tres',full,auto=['year']),r('4','Cuatro',{'year':1999}),r('5','Cinco'),r('6','Seis'),r('7','')]
        seen={'1':{'t':'Uno','d':'2026-12-20'},'5':{'t':'Otro titulo','d':'2026-12-20'},'6':{'t':'Seis','d':'2026-10-01'}}
        self.assertEqual(sorted((x['id'],x['year']) for x in f.pick(rows,seen,DAY)),[('3',0),('4',1999),('5',0),('6',0)]);self.assertEqual(f.pick(rows,seen,DAY)[-1]['id'],'6','the ones already seen, last');self.assertEqual(len(f.pick(rows,seen,DAY,2)),2)
    def go(self,look,n=100,seen={}):
        sent=[];said=[]
        def editor(path,key,body=None):
            self.assertEqual(key,'k')
            if body is not None:sent.append(body);return {}
            return {'seen':seen} if path.endswith('/fichas') else {'items':[{'id':str(i),'body':{'title':'Secreto %d'%i,'kind':'movie'}} for i in range(n)]}
        f.run('k',DAY,editor,look,lambda *a:said.append(' '.join(map(str,a))));return sent,said
    def test_run(self):
        c={'q':'Q1','year':2000,'genres':[],'names':[],'about':''};sent,said=self.go(lambda rows,limits:{r['id']:(c,[]) if r['id']=='0' else (None,[c]) if r['id']=='1' else (None,[]) for r in rows})
        self.assertEqual([len(s['items']) for s in sent],[30,30,30,10,0]);self.assertEqual(next(x for s in sent for x in s['items'] if x['id']=='0'),{'id':'0','t':'Secreto 0','sure':{'q':'Q1','y':2000,'g':[],'n':[],'a':'','e':-1}});self.assertIn('doubt',next(x for s in sent for x in s['items'] if x['id']=='1'));self.assertEqual(len(sent[-1]['all']),100);self.assertNotIn('Secreto',said[0])
    def test_run_stops_when_asked(self):
        n=[0]
        def look(rows,limits):
            n[0]+=1
            if n[0]>1:raise f.Rest('429')
            return {r['id']:(None,[]) for r in rows}
        self.assertEqual([len(s['items']) for s in self.go(look)[0]],[30,0])
    def test_episode_zero(self):
        syn='Un ninja con un zorro dentro quiere ser el jefe de su aldea.';meta={'https://jkanime.net/Naruto/':['','','','',syn],'https://jkanime.net/corta/':['','','','','Corta.']}
        r=lambda i,slug,s,**k:{'id':i,'body':{'title':'T: Episodio 0','aliases':['capitulo-0:'+slug] if slug else ['Otro'],'synopsis':s},**k}
        rows=[r('1','naruto','Episodio 0 de T.'),r('2','naruto',''),r('3','naruto','La escrita a mano.'),r('4','corta',''),r('5','no-esta',''),r('6','',''),r('7','naruto',syn,auto=['synopsis'])]
        self.assertEqual([x['id'] for x in f.synopses(rows,meta)],['1','2','7']);self.assertEqual(f.synopses(rows,meta)[0],{'id':'1','t':'T: Episodio 0','s':syn})
    def test_asks_for_the_whole_list_and_never_looks_up_an_episode_zero(self):
        asked=[];old=f.urllib.request.urlopen
        class R:
            def __enter__(self):return self
            def __exit__(self,*a):pass
            def read(self,n):return b'{}'
        f.urllib.request.urlopen=lambda q,timeout:asked.append(dict(q.header_items())) or R()
        try:f.editor('/api/catalogue-all','k')
        finally:f.urllib.request.urlopen=old
        self.assertEqual(asked[0].get('X-zz-editor'),'1');self.assertEqual(f.pick([{'id':'1','body':{'title':'T: Episodio 0','aliases':['capitulo-0:t']}}],{},DAY),[])
    def test_ages(self):
        for t,n in(('general audiences',0),('not recommended for children under 12',12),('not recommended for children under 7',7),('U certificate',0),('PG certificate',7),('12A certificate',12),('15 certificate',16),('18 certificate',18),('FSK 0',0),('FSK 6',7),('FSK 16',16),('PG-13',12),('R',16),('NC-17',18),('Particularly suitable for kids',None),('',None),(None,None),('certificate',None)):self.assertEqual(f.years_of(t),n,t)
        e=lambda **p:{'claims':{k:[{'mainsnak':{'datavalue':{'value':{'id':i}}}} for i in v] for k,v in p.items()}};names={'es':'not recommended for children under 12','kid':'Particularly suitable for kids','all':'general audiences','u':'U certificate','pg':'PG','r':'R'}
        self.assertEqual(f.age_of(e(P3306=['es'],P1657=['r']),names),12);self.assertEqual(f.age_of(e(P3306=['all','kid'],P1657=['pg']),names),0);self.assertEqual(f.age_of(e(P2629=['u'],P1657=['pg']),names),7);self.assertEqual(f.age_of(e(P2758=['all']),names),-1);self.assertEqual(f.age_of({},names),-1)
    def test_minutes(self):
        v=lambda n,unit='Q7727',rank='normal':{'rank':rank,'mainsnak':{'datavalue':{'value':{'amount':'+%s'%n,'unit':'http://www.wikidata.org/entity/'+unit}}}};m=lambda *r:f.minutes_of({'claims':{'P2047':list(r)}})
        self.assertEqual([m(v(92)),m(v(5400,'Q11574')),m(v(1.5,'Q25235')),m(v(92),v(95)),m(v(60),v(120)),m(v(60),v(120,rank='preferred')),m(v(9999)),m(v(92,'Q1')),m({'mainsnak':{}}),m()],[92,90,90,92,0,120,0,0,0,0])
        self.assertEqual(f.gaps({'body':{'kind':'movie','year':1,'genres':['x'],'aliases':['y']}}),['minutes']);self.assertEqual(f.gaps({'body':{'kind':'series','year':1,'genres':['x'],'aliases':['y']}}),[])
    def test_known_films_get_their_length_without_searching(self):
        sent=[];length=dict(ITEMS['Q1'],claims={**ITEMS['Q1']['claims'],'P2047':[{'mainsnak':{'datavalue':{'value':{'amount':'+111','unit':'http://x/Q7727'}}}}]})
        def editor(path,key,body=None):
            if body is not None:sent.append(body);return {}
            return {'seen':{},'q':{'a':'Q1','b':'mal'}} if path.endswith('/fichas') else {'items':[{'id':str(i),'body':{'title':'T: Episodio 0','aliases':['capitulo-0:t']}} for i in range(100)]}
        f.run('k',DAY,editor,None,lambda *a:None,lambda:{},lambda asked:f.lengths(asked,lambda u,b=None:{'entities':{'Q1':length}},quiet));self.assertEqual(sent[0]['min'],[{'id':'a','q':'Q1','m':111,'e':-1}])
    def test_an_empty_catalogue_changes_nothing(self):self.assertRaises(ValueError,self.go,lambda r,limits:{},5)
if __name__=='__main__':unittest.main()
