"""22/12/2026: a living Mega found elsewhere goes before the deleted one; the chapter's own record is never touched."""
import copy,datetime,json,tempfile,unittest
from pathlib import Path
import mega_otras,run

PARENT='https://jkanime.net/serie-a/';URL=PARENT+'3/';MP4='https://www.mp4upload.com/embed-abcdefgh.html'
def mega(c):return 'https://mega.nz/embed/'+c*8+'#'+c*43
OLD,NEW=mega('a'),mega('b')
class MegaOtras(unittest.TestCase):
 def setUp(self):
  self.now=datetime.datetime.now(datetime.timezone.utc);self.at=self.now.isoformat()
  self.listings={PARENT:{'complete':True,'observedAt':self.at,'episodes':[URL,PARENT+'4/']}}
  self.ok={mega_otras.key(NEW):True,mega_otras.key(OLD):True,run.sha(('Mp4upload\0'+MP4).encode()):True}
 def row(self,**k):return {'url':NEW,'checkedAt':self.at,'source':'animeav1.com',**k}
 def options(self,links,providers):
  state={'episodes':{URL:{'episode':URL,'complete':True,'observedAt':self.at,'providers':providers}},'listings':self.listings};before=copy.deepcopy(state)
  _,files=run.build(state,self.ok,self.now,otras=links);self.assertEqual(state,before)
  import gzip
  return [o['url'] for n,b in files.items() if n.startswith('series/') for e in json.loads(gzip.decompress(b))['episodes'] for o in e['options']]
 def test_goes_before_the_other_mega_and_nothing_is_lost(self):
  p=[{'name':'Mp4upload','family':'mp4upload','links':[MP4]},{'name':'Mega','family':'mega','links':[OLD]}]
  self.assertEqual(self.options({},p),[MP4,OLD]);self.assertEqual(self.options({URL:self.row()},p),[MP4,NEW,OLD])
  self.assertEqual(self.options({URL:self.row()},p[:1]),[MP4,NEW])
  self.assertEqual(self.options({URL:self.row(url=OLD)},p),[MP4,OLD])
 def test_never_more_than_the_app_accepts_nor_unapproved(self):
  full=[{'family':'mega','name':'Mega','url':str(n)} for n in range(24)]
  self.assertIs(mega_otras.add(full,set(),URL,{URL:self.row()},self.ok),full)
  self.assertEqual(mega_otras.add([],set(),URL,{URL:self.row()},{}),[])
 def test_store_checks_each_row_and_can_undo(self):
  with tempfile.TemporaryDirectory() as d:
   old=(self.now-datetime.timedelta(days=8)).isoformat()
   for bad in (self.row(source='otra.example'),self.row(url='https://mega.nz.evil.example/embed/x#y'),self.row(checkedAt=old),self.row(url=mega('c')),None):
    changed,held=mega_otras.store(d,{URL:bad},self.listings,self.ok,self.now);self.assertFalse(changed);self.assertEqual(list(held),[URL])
   self.assertTrue(mega_otras.store(d,{PARENT+'9/':self.row()},self.listings,self.ok,self.now)[1])
   self.assertEqual(mega_otras.load(d),{})
   self.assertEqual(mega_otras.store(d,{URL:self.row()},self.listings,self.ok,self.now),({URL},{}))
   self.assertEqual(mega_otras.store(d,{URL:self.row()},self.listings,self.ok,self.now),(set(),{}))
   self.assertEqual(mega_otras.load(d)[URL]['url'],NEW)
   mega_otras.store(d,{URL:{'url':''}},self.listings,self.ok,self.now);self.assertEqual(mega_otras.load(d),{})
   (Path(d)/mega_otras.FILE).write_text('roto');self.assertEqual(mega_otras.load(d),{})
  with self.assertRaises(ValueError):mega_otras.check_rows({str(n):{} for n in range(10001)})
if __name__=='__main__':unittest.main()
