import unittest
from manual_links import classify,update,report
class T(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(classify(404,''),'dead');self.assertEqual(classify(410,''),'dead')
        self.assertEqual(classify(200,'<h1>File was deleted</h1>'),'dead');self.assertEqual(classify(200,'<video>'),'ok')
        self.assertEqual(classify(200,'<div data-pac="file not found">ok</div><script>x="video not found"</script>'),'ok')
        self.assertEqual(classify(0,''),'unknown');self.assertEqual(classify(503,''),'unknown');self.assertEqual(classify(403,''),'unknown')
    def test_two_days_and_timeouts_do_not_reset(self):
        m,d=update({},{'a':'dead','b':'ok'});self.assertEqual(d,set())
        m,d=update(m,{'a':'unknown'});self.assertEqual(d,set());self.assertEqual(m,{'a':1})
        m,d=update(m,{'a':'dead'});self.assertEqual(d,{'a'})
        m,d=update(m,{'a':'ok'});self.assertEqual(d,set());self.assertEqual(m,{})
        # 17/11: links not checked today (another day's share of fichas) keep their count
        m,d=update({'a':1,'z':2},{'a':'dead'});self.assertEqual(m,{'a':2,'z':2});self.assertEqual(d,{'a','z'})
    def test_report(self):
        r=report([{'title':'B','links':['x','y']},{'title':'A','links':['z']}],{'x'})
        self.assertIn('**B** (1 caídos)',r);self.assertNotIn('**A**',r)
        # S-03: the public issue names the server, never the link itself.
        r=report([{'title':'C','links':['https://powvideo.net/e/abc123']}],{'https://powvideo.net/e/abc123'})
        self.assertIn('powvideo.net',r);self.assertNotIn('abc123',r);self.assertNotIn('https://',r)
    def test_report_puts_first_what_has_no_video(self):
        import manual_links as m
        r=m.report([{'title':'B','links':['https://a.com/1','https://b.com/2']},{'title':'A','links':['https://a.com/3']}],{'https://a.com/1','https://a.com/3'},{'A':1},{'a.com':12})
        order=[r.index(x) for x in ('a.com (12 enlaces mirados)','**A**: 1 capítulo','- a.com: 2','**A** (1 caídos)','**B** (1 caídos)')];self.assertEqual(order,sorted(order))
        many=[{'title':'Ficha '+str(i).zfill(5)+' '+'x'*60,'links':['https://a.com/'+str(i)]} for i in range(2000)]
        r=m.report(many,{f['links'][0] for f in many});self.assertLess(len(r),65000);self.assertIn('fichas más',r)
        self.assertEqual(m.report([{'title':'A','links':['x']}],set(),{},{}),'')
    def test_closed_server_and_unpublished_fichas(self):
        import manual_links as m
        res={**{'https://c.com/'+str(i):'dead' for i in range(10)},**{'https://d.com/'+str(i):'dead' for i in range(10)},'https://d.com/x':'ok','https://e.com/1':'dead'}
        self.assertEqual(m.closed_hosts(res),{'c.com':10})
        memory={'u1':2,'u2':3};where={'u1':'Sigue','u2':'Retirada'};empty={'Retirada':1,'Sigue':1}
        m.forget(memory,where,empty,{'Sigue'});self.assertEqual((memory,where,empty),({'u1':2},{'u1':'Sigue'},{'Sigue':1}))
        m.forget(memory,where,empty,set());self.assertEqual(memory,{'u1':2})  # catalogue without titles: nothing is forgotten
    def test_fichas_read_with_cloud_key_and_fail_visibly(self):
        import json,manual_links as m
        cat=json.dumps({'items':[{'id':'a'},{'id':'b'},{'id':'c'}]})
        ficha=lambda t,u:json.dumps({'body':{'title':t,'episodes':[{'options':[{'url':u}]}]}})
        def editor(answers):
            calls=[];left={k:list(v) for k,v in answers.items()}
            def get(path):calls.append(path);a=left[path];return a.pop(0) if len(a)>1 else a[0]
            return get,calls
        waits=[]
        get,calls=editor({'/api/catalogue-all':[(200,cat)],'/api/titles/a':[(429,'{"error":"slow_down","retry":true}'),(200,ficha('A','https://x/1'))],
                          '/api/titles/b':[(200,ficha('B','https://x/2'))],'/api/titles/c':[(404,'{"error":"not_found"}')]})
        out,nxt,total=m.fichas(get,'k',waits.append)
        self.assertEqual([(f['title'],f['links']) for f in out],[('A',['https://x/1']),('B',['https://x/2'])]);self.assertEqual((nxt,total),(0,3))
        self.assertEqual(calls.count('/api/titles/a'),2);self.assertIn(m.SLOW_DOWN_WAIT,waits);self.assertEqual(waits.count(m.TITLE_PAUSE),2)
        # 17/11: one share per day, the next day goes on where it stopped (and wraps around)
        get,calls=editor({'/api/catalogue-all':[(200,cat)],'/api/titles/a':[(200,ficha('A','u1'))],'/api/titles/b':[(200,ficha('B','u2'))],'/api/titles/c':[(200,ficha('C','u3'))]})
        out,nxt,_=m.fichas(get,'k',lambda s:None,start=2,budget=2);self.assertEqual([f['title'] for f in out],['C','A']);self.assertEqual(nxt,1)
        # 26/12: the titles of the whole catalogue (cards carry them inside body) tell which fichas are still published
        get,_=editor({'/api/catalogue-all':[(200,json.dumps({'items':[{'id':'a','body':{'title':'A'}},{'id':'b','body':{'title':'B'}}]}))],'/api/titles/a':[(200,ficha('A','u1'))]})
        names=set();m.fichas(get,'k',lambda s:None,budget=1,names=names);self.assertEqual(names,{'A','B'})
        # Session refused (the 9/11 failure: «0 fichas, all fine»): now it stops, and the memory is not touched.
        get,_=editor({'/api/catalogue-all':[(200,cat)],'/api/titles/a':[(401,'{"error":"login"}')],'/api/titles/b':[(401,'{"error":"login"}')],'/api/titles/c':[(200,ficha('C','u'))]})
        with self.assertRaises(SystemExit) as e:m.fichas(get,'k',lambda s:None)
        self.assertIn('2 de 3',str(e.exception.code))
        get,_=editor({'/api/catalogue-all':[(200,cat)],'/api/titles/a':[(429,'{"error":"daily_limit"}')],'/api/titles/b':[(200,ficha('B','u'))],'/api/titles/c':[(200,ficha('C','u'))]})
        with self.assertRaises(SystemExit):m.fichas(get,'k',lambda s:None)
        with self.assertRaises(SystemExit) as e:m.fichas(None,'')
        self.assertIn('ZZ_EDITOR_CLOUD_KEY',str(e.exception.code))
    def test_fichas_without_any_video_go_to_the_editor(self):
        import json,manual_links as m
        F=lambda i,*l:{'id':i,'title':i,'links':list(l),'chapters':[list(l)]}
        memory={'a1':2,'a2':3,'b1':2,'b2':1,'d1':2};versions={'a':'va','b':'vb','c':'vc','d':'vd','e':'ve2'}
        entire=m.lost({'d':'vd','e':'ve','gone':'v'},[F('a','a1','a2'),F('b','b1','b2'),F('c')],memory,versions)
        self.assertEqual(entire,{'a':'va','d':'vd'})  # b has a link with one day only, c no links, e changed, gone unpublished; d not read today
        self.assertEqual(m.lost(dict(entire),[F('a','a1','nuevo')],memory,versions),{'d':'vd'})  # a new link: it comes back
        self.assertEqual(m.lost({'b':'?','d':'?','gone':'?'},[F('b','b1','b2')],memory,versions),{'d':'vd'})  # first list put by hand
        self.assertEqual(m.lost({'a':'va'},[],memory,{}),{'a':'va'})  # catalogue without versions: nothing changes
        sent=[];post=lambda d:sent.append(json.loads(d)) or 200
        self.assertEqual(m.tell_editor(entire,100,'k',post),200);self.assertEqual(sent,[{'schema':1,'items':[['a','va'],['d','vd']]}])
        self.assertEqual(m.tell_editor({},100,'k',post),200);self.assertEqual(sent[1]['items'],[])  # all fine again: said too
        self.assertEqual(m.tell_editor({str(i):'v' for i in range(31)},100,'k',post),'no enviado')  # a third at once: a fault, not sent
        self.assertEqual(m.tell_editor(entire,100,'',post),'no enviado');self.assertEqual(len(sent),2)
    def test_cloud_key_only_goes_to_the_editor(self):
        import manual_links as m,urllib.request
        seen=[]
        def fake(req,timeout):seen.append(req);raise OSError('offline')
        # quinta revisión S-05: both the editor read and the provider check go through the no-redirect opener.
        try:
            m.NO_REDIRECT.open=fake;m.editor_get('/api/catalogue','k-1');m.fetch('https://provider.example/e/1')
        finally:del m.NO_REDIRECT.open
        self.assertEqual(seen[0].get_header('X-zz-cloud'),'k-1');self.assertTrue(seen[0].full_url.startswith(m.EDITOR+'/'))
        self.assertIsNone(seen[1].get_header('X-zz-cloud'));self.assertEqual(len(seen),2)
if __name__=='__main__':unittest.main()
