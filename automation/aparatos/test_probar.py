import unittest
import juntar as j,probar as t
OK='<node text="Entra con tu cuenta" hint="Contraseña"/>'
class Fake:
    """A simulated device made up of answers: screens (last one stays), crash and event logs, pids."""
    def __init__(s,kind='mobile',screens=(OK,),crash='',events='',pids=('7',),install='Success'):s.kind,s.screens,s.crash,s.events,s.pids,s.ins=kind,list(screens),crash,events,list(pids),install;s.calls=[];s.p=t.PACKAGE[kind]
    def __call__(s,*a,timeout=60,ok=False):
        a=[str(x) for x in a];s.calls.append(a);j=' '.join(a)
        if a[0]=='install':return s.ins(a) if callable(s.ins) else s.ins
        if 'pidof' in a:return s.pids.pop(0) if len(s.pids)>1 else s.pids[0]
        if 'crash' in a:return s.crash
        if 'events' in a:return s.events
        if 'cat' in a:return s.screens.pop(0) if len(s.screens)>1 else s.screens[0]
        return ''
    def app(s):return t.App(s.kind,s,lambda n:None)
CRASH='--------- beginning of crash\n12-29 E AndroidRuntime: FATAL EXCEPTION: main\n12-29 E AndroidRuntime: Process: %s, PID: 7\n12-29 E AndroidRuntime: java.lang.IllegalStateException: roto\n'
class Tests(unittest.TestCase):
    def test_fine(self):
        for kind in('mobile','tv'):
            f=Fake(kind);self.assertEqual(t.visit(f.app(),'nueva.apk','anterior.apk'),'');self.assertEqual([c[-1] for c in f.calls if c[0]=='install'],['anterior.apk','nueva.apk']);self.assertEqual(any('user_rotation' in c for c in f.calls),kind=='mobile')
    def test_each_fault(self):
        for f,why in((Fake(crash=CRASH%t.PACKAGE['mobile']),'se cierra sola'),(Fake(events='I am_anr  : [0,7,tv.jkanime.mobile,1]'),'congelada'),(Fake(screens=('<node text="Otra cosa"/>',)),'pantalla de entrar'),(Fake(screens=('',),pids=('',)),'no se queda abierta'),
          (Fake(pids=('7','8')),'vuelto a abrir sola'),(Fake(install='Failure [INSTALL_FAILED_VERSION_DOWNGRADE]'),'no se deja instalar'),(Fake(install=lambda a:'Success' if a[-1]=='vieja' else 'Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE]'),'encima de la anterior')):
            self.assertIn(why,t.visit(f.app(),'nueva','vieja'))
        self.assertEqual(t.visit(Fake(crash=CRASH%'com.android.systemui').app(),'nueva'),'','another program closing is not ours')
        with self.assertRaises(t.Device):t.visit(Fake(install='Failure [INSTALL_FAILED_INSUFFICIENT_STORAGE]').app(),'nueva')
    def test_notice_left_by_the_previous_one(self):
        """30/12: on Android 8 the previous version closed by itself and its notice covered the new one."""
        f=Fake(screens=('<node text="ZZAnime keeps stopping"/><node text="Close app"/>','<node text="Apps"/>',OK));self.assertEqual(t.visit(f.app(),'nueva','vieja'),'')
        self.assertEqual(sum(c[-2:]==['keyevent','4'] for c in f.calls),1);back=next(i for i,c in enumerate(f.calls) if c[-2:]==['keyevent','4']);self.assertLess(back,next(i for i,c in enumerate(f.calls) if c[0]=='install' and c[-1]=='nueva'))
    def test_only_blames_what_is_sure(self):
        say=lambda *a:(lambda x=list(a):x.pop(0))
        def dead():raise t.Device('no contesta')
        self.assertEqual(t.judge(say(''),None)['result'],'bien');self.assertEqual(t.judge(say('x',''),None)['result'],'bien');self.assertEqual(t.judge(say('x','x'),say(''))['result'],'mal');self.assertEqual(t.judge(say('x','x'),say('y'))['result'],'no');self.assertEqual(t.judge(dead,None)['result'],'no')
    def test_plan(self):
        olds=['mobile-318.apk','mobile-319.apk','mobile-319.json','mobile-320.apk','tv-320.apk'];now={'mobile':320,'tv':321};r=j.plan({'schema':1},now,olds);self.assertEqual(len(r),4);self.assertEqual({(x['kind'],x['old']) for x in r},{('mobile',319),('tv',320)})
        self.assertEqual(j.plan({'mobile':{'code':320,'result':'bien'},'tv':{'code':321,'result':'no','tries':3}},now,olds),[]);self.assertEqual({x['kind'] for x in j.plan({'mobile':{'code':319,'result':'bien'},'tv':{'code':321,'result':'mal'}},now,olds)},{'mobile'})
        self.assertEqual(len(j.plan({'mobile':{'code':320,'result':'bien'}},now,olds,'mobile')),2,'by hand, again');self.assertEqual(j.plan({},{'tv':1},[])[0]['old'],0)
    def test_join(self):
        asked=j.plan({},{'mobile':320},[]);r=lambda d,x,c=320:{'kind':'mobile','device':d,'code':c,'result':x,'why':'se cierra sola'}
        a=j.join({'schema':1},asked,[r('Móvil nuevo','bien'),r('Móvil antiguo','bien')],5);self.assertEqual((a['mobile']['result'],a['mobile']['tries'],j.notice(a)),('bien',1,''))
        b=j.join({},asked,[r('Móvil nuevo','bien')],5);self.assertEqual(b['mobile']['result'],'no');self.assertEqual(j.join(b,asked,[],6)['mobile']['tries'],2)
        c=j.join(b,asked,[r('Móvil nuevo','mal'),r('Móvil antiguo','bien',319)],5);self.assertEqual(c['mobile']['result'],'mal');self.assertIn('Móvil 320, en «Móvil nuevo»: se cierra sola',j.notice(c))
if __name__=='__main__':unittest.main()
