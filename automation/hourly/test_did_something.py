import io,json,unittest,urllib.error,zipfile
import did_something as d
T='2026-12-29T20:46:59.1234567Z '
def log(*lines):return '\n'.join(T+l for l in lines)
GOOD={
 'fichas.yml':'looked 35 of 240 sure 22 doubt 13 episode 0 33 with synopsis 29  second search rested: maxlag',
 'synopsis-es.yml':'{"checkedAt": "x", "asked": 13, "translated": 0, "failed": 0, "noDescription": 13, "stoppedByBudget": false}',
 'manual-links.yml':'{"sin_video": 89, "editor": 200, "fichas": 129, "of": 1145, "next": 532, "links": 606, "dead": 1955, "unknown": 73}',
 'catalogue-maintenance.yml':'{"state": "complete", "fetched": 0, "requested": 0, "stored": 833, "aiCalls": 0}',
 'premieres.yml':'48 shows · 36 premieres · 27 with number · 48 with cover',
 'listas.yml':'120 on the air · 3 finished · 2 new · 1 left out · 0 failed',
 'supabase-backup.yml':'Ya hay copia de 20261228 11:23 UTC (menos de 40 h): esta vuelta no copia.',
 'examen-seguridad.yml':'Examen: 108 puertas probadas, 0 abiertas, 0 sin contestar',
 'supabase-restore-test.yml':'Copia restaurada de verdad: 80 tablas con todas sus filas, 107 funciones y 5 reglas de acceso, sin errores.',
 'gitlab-mirror.yml':'Subida a GitLab: móvil 320, TV 321','guardian.yml':'Revisión terminada y entregada.','visita.yml':'aviso: none',
 'provider-hourly.yml':'##[group]Run python3 run.py --collect --publish\n'+T+'{"newsUnchanged": true, "aiCalls": 0}\n'+T+'{"portada": "puesta", "series": 6}'}
class Tests(unittest.TestCase):
    def test_every_task_is_understood_when_it_works(self):
        self.assertEqual(set(GOOD),set(d.RULES))
        for f,l in GOOD.items():self.assertEqual(d.judge(f,log('ruido',l,'Post job cleanup.'))[0],'',f)
    def test_zero_where_there_must_be_something(self):
        bad={'fichas.yml':'looked 35 of 240 sure 22 doubt 13 episode 0 0 with synopsis 0 ','synopsis-es.yml':'"asked": 13, "translated": 0, "failed": 13',
         'manual-links.yml':'"of": 0, "next": 0, "links": 0, "dead": 0, "unknown": 0','catalogue-maintenance.yml':'"stored": 0','premieres.yml':'48 shows · 36 premieres · 0 with number',
         'listas.yml':'0 on the air · 0 finished · 0 new · 0 left out · 9 failed','supabase-restore-test.yml':'Copia restaurada de verdad: 80 tablas con todas sus filas, 0 funciones y 5 reglas de acceso, sin errores.'}
        for f,l in bad.items():self.assertTrue(d.judge(f,log(l))[0],f)
        self.assertTrue(d.judge('fichas.yml',log('looked 0 of 240 sure 0 doubt 0 episode 0 33 with synopsis 29 '))[0]);self.assertEqual(d.judge('fichas.yml',log('looked 0 of 0 sure 0 doubt 0 episode 0 33 with synopsis 29 '))[0],'')
        self.assertTrue(d.judge('manual-links.yml',log('"of": 9, "next": 0, "links": 40, "dead": 0, "unknown": 40'))[0])
        self.assertIn('ya no dice',d.judge('supabase-backup.yml',log('Copia completa con TLS verificado: 900 bytes cifrados en 1 trozos, 0 tablas con datos.'))[0])
    def test_silence_inner_failures_and_what_the_tests_print(self):
        self.assertIn('ya no dice',d.judge('fichas.yml',log('nada'))[0])
        self.assertIn('ya no dice',d.judge('guardian.yml',log('\x1b[36;1mecho "Revisión terminada y entregada."\x1b[0m'))[0]) # the command, not its answer
        self.assertIn('por dentro',d.judge('fichas.yml',log(GOOD['fichas.yml'],'##[error]Process completed with exit code 1.'))[0])
        start='##[group]Run python3 run.py --collect --publish'
        self.assertEqual(d.judge('provider-hourly.yml',log('{"helpChainError": "OSError: help down"}','{"portada": "reintento"}',GOOD['provider-hourly.yml']))[0],'')
        self.assertIn('portada',d.judge('provider-hourly.yml',log(start,'{"newsUnchanged": true}','{"portada": "reintento", "error": "OSError"}'))[0])
        self.assertIn('partes',d.judge('provider-hourly.yml',log(start,'{"extraChannelError": "KeyError: x"}','{"realAppAccepted": true}'))[0])
        self.assertIn('ya no dice',d.judge('provider-hourly.yml',log('{"newsUnchanged": true}'))[0])
        self.assertIn('mirar',d.judge('visita.yml',log('No se ha podido mirar; otra vez será.','aviso: none'))[0])
    def test_waits_for_several_bad_runs_and_forgets_when_it_works(self):
        m={};self.assertEqual(d.remember(m,'fichas.yml',1,'x',{}),'');self.assertEqual(d.remember(m,'fichas.yml',1,'x',{}),'','the same run counts once')
        self.assertIn('fichas: x',d.remember(m,'fichas.yml',2,'x',{}));self.assertIn('x',d.remember(m,'fichas.yml',2,'',{}));self.assertEqual(d.remember(m,'fichas.yml',3,'',{}),'')
    def test_a_count_that_falls_to_less_than_half(self):
        m={};f='catalogue-maintenance.yml'
        for i,v in enumerate((800,810,820,833)):self.assertEqual(d.remember(m,f,i,'',{'stored':v}),'')
        self.assertEqual(d.remember(m,f,10,'',{'stored':90}),'');say=d.remember(m,f,11,'',{'stored':90});self.assertIn('solo ve 90',say);self.assertEqual(m[f]['counts']['stored'],[800,810,820,833])
        for i in range(12,30):say=d.remember(m,f,i,'',{'stored':90})
        self.assertEqual(say,'','after ten looks that is what there is');json.dumps(m)
    def test_reads_only_new_runs_and_survives(self):
        class Git:
            def __init__(s):s.id=1;s.down=False
            def call(s,method,path):
                if s.down:raise urllib.error.URLError('x')
                return {'workflow_runs':[{'id':s.id}] if 'fichas' in path else []}
        g=Git();m={};seen=[];read=lambda gh,run:(seen.append(run),log('nada'))[1]
        self.assertEqual(d.look(g,m,read),[]);self.assertEqual(d.look(g,m,read),[]);self.assertEqual(seen,[1]);g.id=2;lines=d.look(g,m,read);self.assertEqual(len(lines),1);self.assertIn('ya no dice',lines[0])
        g.down=True;self.assertEqual(d.look(g,m,read),lines,'the warning stays while it cannot be read')
        g.down=False;g.id=3
        def broken(gh,run):raise zipfile.BadZipFile('x')
        self.assertEqual(d.look(g,m,broken),lines);self.assertEqual(m['fichas.yml']['run'],2)
    def test_the_key_never_goes_to_the_file_address(self):
        z=io.BytesIO()
        with zipfile.ZipFile(z,'w') as f:f.writestr('0_a.txt','uno');f.writestr('1_b.txt','dos');f.writestr('a/1_x.txt','no')
        asked=[]
        class Body(io.BytesIO):
            def __enter__(s):return s
            def __exit__(s,*a):return False
        class Opener:
            def open(s,req,timeout):
                asked.append(req)
                if len(asked)==1:raise urllib.error.HTTPError(req.full_url,302,'',{'Location':'https://files/x'},None)
                return Body(z.getvalue())
        gh=type('G',(),{'base':'https://api/r','token':'secreta'})()
        self.assertEqual(d.log_of(gh,7,Opener()),'uno\ndos');self.assertIn('secreta',str(asked[0].unredirected_hdrs));self.assertNotIn('secreta',str(asked[1].unredirected_hdrs)+str(asked[1].headers))
if __name__=='__main__':unittest.main()
