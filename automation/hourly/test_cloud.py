import unittest,datetime,gzip,hashlib,json
from run import build,record_recent,COLLECTION_BATCHES,RETRY_SECONDS
class CloudTests(unittest.TestCase):
 def test_frequent_collection_is_bounded(self):
  self.assertEqual(COLLECTION_BATCHES,2)
  self.assertEqual(RETRY_SECONDS,900)
  from pathlib import Path
  local=Path(__file__).parent/"hourly.yml"
  target=local if local.exists() else Path(__file__).resolve().parents[2]/".github/workflows/provider-hourly.yml"
  workflow=target.read_text(encoding="utf-8")
  self.assertIn("2-59/5 * * * *",workflow)
  self.assertIn("cancel-in-progress: false",workflow)
 def fixture(self):
  now=datetime.datetime.now(datetime.timezone.utc);parent='https://jkanime.net/test/';url=parent+'1/';link='https://mega.nz/embed/example#key';name='Mega'
  state={'listings':{parent:{'complete':True,'observedAt':now.isoformat(),'episodes':[url]}},'episodes':{url:{'complete':True,'observedAt':now.isoformat(),'providers':[{'name':name,'family':'mega','links':[link]}]}}}
  return now,parent,url,state,{hashlib.sha256((name+'\0'+link).encode()).hexdigest():True}
 def test_valid_observed_episode(self):
  now,parent,url,s,a=self.fixture();index,files=build(s,a,now);self.assertEqual(len(index['series']),1);self.assertEqual(len([n for n in files if n.startswith('series/')]),1)
  # 10/11 (app 180): one free episode list per bucket, with families but never the links.
  lists=[n for n in files if n.startswith('lista/')];self.assertEqual(len(lists),1);self.assertEqual(len(files),2)
  import gzip;body=gzip.decompress(files[lists[0]]);listed=json.loads(body)['series'];key=hashlib.sha256(parent.encode()).hexdigest()
  self.assertEqual(index['lists'][key[:2]]['path'],lists[0]);self.assertEqual(listed[key]['episodes'][0]['url'],url)
  self.assertTrue(listed[key]['episodes'][0]['families']);self.assertNotIn(b'"options"',body);self.assertNotIn(b'mp4upload.com',body)
 def test_existing_homepage_chapter_is_not_lost_by_skip(self):
  now,parent,url,s,a=self.fixture();record_recent(s,[url],now);index,_=build(s,a,now)
  self.assertEqual(len(index['feed']['episodes']),1)
  before=s['newsSeen'][url];record_recent(s,[url],now+datetime.timedelta(hours=1));self.assertEqual(s['newsSeen'][url],before)
 def test_recent_requires_archived_identity_and_listing(self):
  now,parent,url,s,a=self.fixture();record_recent(s,['https://example.com/test/1/',parent+'999/'],now);self.assertEqual(s['newsSeen'],{})
  s['listings'][parent]['episodes']=[];record_recent(s,[url],now);self.assertEqual(s['newsSeen'],{})
 def test_unapproved_excluded(self):
  now,_,_,s,_=self.fixture()
  with self.assertRaises(ValueError):build(s,{},now)
 def test_unlisted_excluded(self):
  now,parent,_,s,a=self.fixture();s['listings'][parent]['episodes']=[]
  with self.assertRaises(ValueError):build(s,a,now)
 def test_old_kept_with_real_date(self):
  # Chapters never expire (Robin, 30/10): an old observation stays published with its original date.
  now,_,url,s,a=self.fixture();old=(now-datetime.timedelta(days=40)).isoformat();s['episodes'][url]['observedAt']=old
  index,files=build(s,a,now);row=json.loads(gzip.decompress(next(b for n,b in files.items() if n.startswith('series/'))))
  self.assertEqual([(e['url'],e['observedAt']) for e in row['episodes']],[(url,old)])
 def test_future_excluded(self):
  now,_,url,s,a=self.fixture();s['episodes'][url]['observedAt']=(now+datetime.timedelta(hours=1)).isoformat()
  with self.assertRaises(ValueError):build(s,a,now)
 def test_same_content_reusable(self):
  now,_,_,s,a=self.fixture();one=build(s,a,now);two=build(s,a,now);self.assertEqual(one,two)
 def test_android_legacy_utc_format(self):
  now,_,_,s,a=self.fixture();index,_=build(s,a,now);self.assertTrue(index['createdAt'].endswith('Z'));self.assertNotIn('+00:00',index['createdAt'])
 def test_renewing_old_episode_does_not_create_a_new_release(self):
  now,_,url,s,a=self.fixture();index,_=build(s,a,now);self.assertEqual(index['feed']['episodes'],[])
  seen=(now-datetime.timedelta(days=2)).isoformat();s['newsSeen']={url:seen};index,_=build(s,a,now)
  self.assertEqual(index['feed']['episodes'][0]['firstSeenAt'],seen)
  self.assertEqual(index['feed']['episodes'][0]['number'],1)
 def test_old_news_not_presented_as_current(self):
  now,_,url,s,a=self.fixture();s['newsSeen']={url:(now-datetime.timedelta(days=8)).isoformat()};index,_=build(s,a,now);self.assertEqual(index['feed']['episodes'],[])
class DeployRetry(unittest.TestCase):
 def attempt(self,failures):
  import run,subprocess,io,contextlib
  calls=[];pauses=[];out=io.StringIO()
  def fake(args,**kw):
   calls.append((args,kw))
   if len(calls)<=failures:raise subprocess.CalledProcessError(1,args,output='https://secreto.invalid/ token=abcdef0123456789abcdef',stderr='ERROR A request to the Cloudflare API (/accounts/3407d0/x) failed. Bad Gateway [code: 10013] clave-privada')
   return 'ok'
  with contextlib.redirect_stdout(out):
   try:result=run.deploy_channel(['node','x','deploy'],run=fake,pause=pauses.append,env={'K':'V'})
   except subprocess.CalledProcessError:result='error'
  return result,calls,pauses,out.getvalue()
 def test_first_try(self):
  result,calls,pauses,out=self.attempt(0);self.assertEqual((result,len(calls),pauses,out),('ok',1,[],''))
 def test_wrangler_gets_only_its_own_key(self):
  import run
  env=run.deploy_env({'PATH':'/bin','HOME':'/h','CLOUDFLARE_API_TOKEN':'t','ZZ_SIGNING_KEY':'x','ZZ_SIGNING_KEY_V2':'x','ZZ_CHANNEL_KEY':'x','ZZ_COLLECTOR_KEY':'x','ZZ_EDITOR_CLOUD_KEY':'x','ZZ_HELP_KEY':'x','GH_TOKEN':'x','GITHUB_TOKEN':'x','ACTIONS_RUNTIME_TOKEN':'x'})
  self.assertEqual(env,{'PATH':'/bin','HOME':'/h','CLOUDFLARE_API_TOKEN':'t','WRANGLER_SEND_METRICS':'false'})
  source=(run.W/'run.py').read_text(encoding='utf-8');self.assertIn('*secrets],env=deploy_env(os.environ))',source)
 def test_passing_error_is_retried(self):
  result,calls,pauses,out=self.attempt(2);self.assertEqual((result,len(calls),pauses),('ok',3,[20,60]));self.assertTrue(all(c==(['node','x','deploy'],{'env':{'K':'V'}}) for c in calls))
 def test_lasting_error_still_fails(self):
  result,calls,pauses,out=self.attempt(9);self.assertEqual((result,len(calls),pauses),('error',3,[20,60]))
 def test_public_log_carries_only_known_words(self):
  out=self.attempt(1)[3];self.assertEqual(json.loads(out),{'deployFailed':1,'exit':1,'codes':['10013'],'words':['Bad Gateway']})
  for secret in ('secreto','token','abcdef','clave','3407d0','http'):self.assertNotIn(secret,out)
if __name__=='__main__':unittest.main()
