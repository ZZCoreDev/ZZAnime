import json,unittest,urllib.error
import examen as e
DOORS={'functions':[{'name':'zz_editor_app_public','args':[],'anon':True},{'name':'cerrada','args':['p_a','p_b'],'anon':False},{'name':'con_llave','args':[],'anon':True}],'tables':[{'name':'cuentas','rls':True,'anon':False}],'buckets':0}
GOOD={'content-security-policy':"default-src 'none'; x",'strict-transport-security':'max-age=1','x-content-type-options':'nosniff','cross-origin-opener-policy':'same-origin-allow-popups'}
def world(**change):
    seen=[]
    def ask(url,body=None,headers=None):
        seen.append((url,body,headers))
        for k,v in change.items():
            if CASES[k] in url:return v
        if url=='http://zzanime.uk/':return 301,{'location':'https://zzanime.uk/'},''
        if url=='https://editor.zzanime.uk/':return 302,{'location':'https://x.cloudflareaccess.com/y'},''
        if url.startswith('https://zzanime.uk/'):return 200,GOOD,'todo bien'
        return 401,{},'{"code":"42501"}'
    return ask,seen
CASES={'cerrada':'/rpc/cerrada','llave':'/rpc/con_llave','tabla':'/rest/v1/cuentas','cloud':'/api/cloud/fichas','servicio':'/functions/v1/device-link','puerta':'https://editor.zzanime.uk/','portada':'https://zzanime.uk/ver/','js':'ver.js','http':'http://zzanime.uk/'}
class Tests(unittest.TestCase):
    def test_all_closed(self):
        ask,seen=world();r=e.exam(DOORS,ask);self.assertEqual((r['open'],r['unread']),([],0));self.assertEqual(r['asked'],len(seen))
        self.assertFalse(any('app_public' in u for u,_,_ in seen),'open on purpose: not asked');self.assertIn((e.BASE+'/rest/v1/rpc/cerrada',{'p_a':None,'p_b':None},{'apikey':e.KEY}),seen)
        self.assertTrue(all('Authorization' not in (h or {}) for _,_,h in seen));self.assertTrue(all('limit=0' in u for u,_,_ in seen if '/rest/v1/cuentas' in u),'no rows, ever')
    def test_each_open_door_is_seen(self):
        for k,answer,kind in (('cerrada',(200,{},'null'),'funcion'),('cerrada',(400,{},'{"code":"22023"}'),'funcion'),('cerrada',(404,{},'other'),'funcion'),('llave',(200,{},'[]'),'funcion'),('tabla',(200,{},'[]'),'tabla'),('cloud',(200,{},'{}'),'reservada'),('servicio',(200,{},'{}'),'servicio'),
          ('puerta',(200,{},'<html>'),'editor'),('puerta',(302,{'location':'https://malo.example/'},''),'editor'),('http',(200,{},''),'cabecera'),('portada',(200,{**GOOD,'x-content-type-options':''},''),'cabecera'),('js',(200,GOOD,'x="sb_secret_abc"'),'llave')):
            self.assertIn(kind,[a for a,_ in e.exam(DOORS,world(**{k:answer})[0])['open']],(k,answer))
        self.assertEqual(e.exam(DOORS,world(cerrada=(404,{},'{"code":"PGRST202"}'))[0])['open'],[])
        bad={'functions':DOORS['functions'],'tables':[{'name':'cuentas','rls':False,'anon':True}],'buckets':2};self.assertEqual([k for k,_ in e.exam(bad,world()[0])['open']],['cajon','fila','tabla'])
    def test_no_answer_is_not_an_open_door(self):
        r=e.exam(DOORS,world(cerrada=None)[0]);self.assertEqual((r['open'],r['unread']),([],1))
        waits=[];n=[]
        class Down:
            def open(s,req,timeout):n.append(1);raise urllib.error.URLError('x')
        self.assertIsNone(e.ask('https://x/',wait=waits.append,opener=Down()));self.assertEqual((len(n),waits),(3,[5,10]))
    def test_the_public_notice_names_nothing(self):
        r=e.exam(DOORS,world(cerrada=(200,{},'null'),tabla=(200,{},'[]'))[0]);t=e.notice(r);self.assertIn('1 funciones',t);self.assertNotIn('cerrada',t.replace('cerradas',''));self.assertNotIn('cuentas',t.split('\n\n')[0]);json.dumps(r)
        self.assertEqual(set(e.WHAT),{'funcion','tabla','fila','cajon','reservada','servicio','cabecera','llave','editor'})
if __name__=='__main__':unittest.main()
