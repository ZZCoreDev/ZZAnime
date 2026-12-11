import copy,datetime,json,tempfile,unittest
from pathlib import Path
import archive_state,kept_links as K,link_health,run as pipeline
S='https://jkanime.net/prueba/';U=S+'1/'
MEGA='https://mega.nz/embed/AAAAAAA%d#'+'k'*43;WISH='https://hgcloud.to/e/aaaaaaaaaa%d'
def ep(at,links,**kw):
 return {'episode':U,'observedAt':at,'complete':True,'providers':[{'family':f,'name':n,'links':[u]} for f,n,u in links],**kw}
def state(e):return {'episodes':{U:e},'listings':{S:{'series':S,'title':'Prueba','episodes':[U],'observedAt':e['observedAt'],'complete':True}}}
A='2026-11-20T00:00:00Z';B='2026-12-05T00:00:00Z';C='2026-12-09T00:00:00Z';NOW=datetime.datetime(2026,12,11,tzinfo=datetime.timezone.utc)
old=ep(A,[('mega','Mega',MEGA%1),('streamwish','Streamwish',WISH%1)]);new=ep(B,[('mega','Mega',MEGA%2)])
def merged(*eps):
 s=state(copy.deepcopy(eps[0]))
 for e in eps[1:]:archive_state.merge(s,state(copy.deepcopy(e)))
 return s
def options(s,health,approved=None,**kw):
 ok={K.key(p['name'],u):True for e in list(s['episodes'].values())+K.queries(s) for p in e['providers'] for u in p['links']}
 import gzip
 index,files=pipeline.build(s,ok if approved is None else approved,NOW,kept=health,**kw)
 return [[o['url'] for o in e['options']] for b in [json.loads(gzip.decompress(v)) for k,v in files.items() if k.startswith('series/')] for e in b['episodes']]
class Kept(unittest.TestCase):
 def test_nothing_is_lost_and_nothing_is_mixed(self):
  e=merged(old,new)['episodes'][U]
  self.assertEqual([p['links'] for p in e['providers']],[[MEGA%2]]);self.assertEqual([(r['url'],r['goneAt']) for r in e['kept']],[(MEGA%1,B),(WISH%1,B)])
 def test_survives_more_readings_saving_and_returning(self):
  s=merged(old,new,ep(C,[('mega','Mega',MEGA%3)]))
  with tempfile.TemporaryDirectory() as d:
   archive_state.save(d,s);e=archive_state.load(d)['episodes'][U]
  self.assertEqual({r['url'] for r in e['kept']},{MEGA%1,MEGA%2,WISH%1})
  back=merged(old,new,ep(C,[('mega','Mega',MEGA%1)]))['episodes'][U]
  self.assertEqual({r['url'] for r in back['kept']},{MEGA%2,WISH%1},'listed again: normal, not twice')
 def test_older_or_unchanged_reading_changes_nothing(self):
  self.assertNotIn('kept',merged(new,old)['episodes'][U]);same=ep(B,[('mega','Mega',MEGA%1),('streamwish','Streamwish',WISH%1)]);self.assertIs(K.carry(old,same),same)
 def test_another_source_is_not_trusted(self):
  self.assertNotIn('kept',merged({**old,'sourceSeries':'https://tioanime.com/anime/x'},new)['episodes'][U])
 def test_only_alive_is_shown_and_last(self):
  s=merged(old,new);k=lambda n,u:K.key(n,u)
  self.assertEqual(options(s,{}),[[MEGA%2]],'not read yet: stored only')
  self.assertEqual(options(s,{k('Mega',MEGA%1):{'state':'alive'},k('Streamwish',WISH%1):{'state':'dead'}}),[[MEGA%2,MEGA%1]])
  self.assertEqual(options(s,None),[[MEGA%2]],'off')
 def test_app_validator_and_empty_chapter(self):
  s=merged(old,new);alive={K.key('Mega',MEGA%1):{'state':'alive'}}
  self.assertEqual(options(s,alive,{K.key('Mega',MEGA%2):True}),[[MEGA%2]],'never without the app validator')
  self.assertEqual(options(s,{},{K.key('Mega',MEGA%1):True,K.key('Streamwish',WISH%1):True}),[[MEGA%1,WISH%1]],'nothing else: stored links are better than none')
  with self.assertRaises(ValueError,msg='dead: never'):options(s,{K.key('Mega',MEGA%1):{'state':'dead'}},{K.key('Mega',MEGA%1):True})
 def test_app_limit_of_24(self):
  many=ep(B,[('filemoon','Filemoon','https://filemoon.sx/e/%012d'%n) for n in range(23)]);s=merged(old,many)
  health={K.key(r['name'],r['url']):{'state':'alive'} for r in s['episodes'][U]['kept']};self.assertEqual(len(options(s,health)[0]),24)
 def test_odd_rows_are_ignored(self):
  bad=[None,{'family':'voe','name':'VOE','url':'https://voe.sx/e/a','goneAt':B},{'family':'mega','name':'Mega','url':'javascript:x','goneAt':B},{'family':'mega','name':'Mega','url':MEGA%1},{'family':'mega','name':'x'*71,'url':MEGA%1,'goneAt':B}]
  self.assertEqual(K.rows({'kept':bad}),[]);self.assertNotIn('kept',K.carry(None,{**new,'kept':bad}))
 def test_check_reads_in_turns_and_waits(self):
  s=merged(old,new);calls=[];kinds={'mega':(200,'[{"s":1,"at":"x"}]'),'stream':(200,'x '+link_health.GONE)}
  def fetcher(u):calls.append(u);return kinds['mega' if 'mega' in u else 'stream']
  with tempfile.TemporaryDirectory() as d:
   r=K.check(d,s,now=1e9,fetcher=fetcher,sleep=lambda x:calls.append(x));self.assertEqual((r['kept'],r['checked'],r['alive'],r['dead']),(2,2,1,1));self.assertIn(2.5,calls)
   n=len(calls);self.assertEqual(K.check(d,s,now=1e9+3600,fetcher=fetcher)['checked'],0);self.assertEqual(len(calls),n)
   self.assertEqual(K.check(d,s,now=1e9+3*86400,fetcher=fetcher)['checked'],1,'dead read again once, alive after a month')
   def down(u):raise OSError()
   self.assertEqual(K.check(d,s,now=1e9+40*86400,fetcher=down)['alive'],0)
   (Path(d)/K.FILE).write_text('roto');self.assertEqual(K.load(d),{})
 def test_turns_by_server(self):
  e={**new,'kept':[{'family':'vidhide','name':'Vidhide','url':'https://vidhidevip.com/embed/aaaaaaaa%02d'%n,'goneAt':C} for n in range(20)]+[{'family':'mega','name':'Mega','url':MEGA%7,'goneAt':B}]};calls=[]
  with tempfile.TemporaryDirectory() as d:K.check(d,state(e),now=1e9,limit=4,fetcher=lambda u:(calls.append(u),(404,''))[1],sleep=lambda x:None)
  self.assertEqual(len(calls),4);self.assertTrue(any('mega' in u for u in calls))
if __name__=='__main__':unittest.main()
