"""30/12/2026 (Robin): probador de las apps. Abre la versión publicada en un aparato simulado y mira que arranca, que sale la
entrada, que no se cierra sola y que se puede poner encima de la anterior. Sin cuenta y sin datos de nadie.
Uso: probar.py <mobile|tv> <aparato> <carpeta con nueva.apk y anterior.apk> <resultado.json> [versión]
Resultado: «bien», «mal» (falla la nueva dos veces y la anterior no) o «no» (no se pudo mirar: nunca se culpa a la app)."""
import json,re,subprocess,sys,time
from pathlib import Path
PACKAGE={'mobile':'tv.jkanime.mobile','tv':'tv.jkanime.web'}
# Any of these means that the entry screen is up (login, link with the phone, or the maintenance notice, which is ours too).
ENTRY=re.compile(r'Entra con|Tu nombre de usuario|Conectar con el m[oó]vil|Contraseña|mantenimiento',re.I)
STOPPED=re.compile(r'(keeps stopping|has stopped|Close app|se ha detenido|deja de funcionar)',re.I)
class Device(Exception):"""The simulated device itself failed: it says nothing about the app."""
def adb(*a,timeout=60,ok=False):
    try:r=subprocess.run(['adb',*map(str,a)],capture_output=True,timeout=timeout)
    except subprocess.TimeoutExpired:raise Device('no contesta')
    out=(r.stdout+(b'' if r.returncode==0 else r.stderr)).decode('utf8','replace')
    if r.returncode and not ok:raise Device('adb '+str(a[0])+': '+out.strip()[-160:])
    return out
def texts(xml):return ' | '.join(t for t in re.findall(r'(?:text|content-desc|hint)="([^"]+)"',xml))
def faults(package,crash,events):
    """What Android wrote down about our app: a crash, a freeze or being killed for it. '' when nothing."""
    if re.search(r'Process: '+re.escape(package)+r'\b',crash):
        m=re.search(r'Process: '+re.escape(package)+r'\b.*\n(?:.*?AndroidRuntime: )?([\w.$]+(?:Exception|Error)[^\n]{0,120})',crash);return 'se cierra sola'+(' ('+m[1].strip()+')' if m else '')
    m=re.search(r'am_crash.*'+re.escape(package)+r'\b,?([^\n]{0,200})',events)
    if m:w=re.search(r'[\w.$]+(?:Exception|Error)[^\n]*',m[1]);return 'se cierra sola'+(' ('+w[0].rstrip(' ]')[:140]+')' if w else '')
    if re.search(r'am_anr.*'+re.escape(package)+r'\b',events):return 'se queda congelada'
    return ''
class App:
    def __init__(self,kind,adb=adb,sleep=time.sleep):self.kind=kind;self.p=PACKAGE[kind];self.adb=adb;self.sleep=sleep;self.last=''
    def pid(self):return self.adb('shell','pidof',self.p,ok=True).strip()
    def fault(self):return faults(self.p,self.adb('logcat','-b','crash','-d',ok=True),self.adb('logcat','-b','events','-d',ok=True))
    def trace(self):
        """What Android wrote about our crash, for whoever has to fix it (only class names: there is no account in this device)."""
        said=[l for l in self.adb('logcat','-b','events','-d',ok=True).splitlines() if re.search(r'am_(crash|anr|proc_died|kill)',l) and self.p in l]
        t='\n'.join(l for l in self.adb('logcat','-b','all','-d','-v','brief',ok=True).splitlines() if re.match(r'[EF]/(AndroidRuntime|DEBUG|art|ActivityManager|libc)',l))
        return '\n'.join(said[-6:])+'\n'+t[-5000:]
    def open(self):self.adb('shell','monkey','-p',self.p,'-c','android.intent.category.'+('LEANBACK_LAUNCHER' if self.kind=='tv' else 'LAUNCHER'),'1',ok=True)
    def screen(self):
        self.adb('shell','uiautomator','dump','/sdcard/zz.xml',ok=True);self.last=texts(self.adb('shell','cat','/sdcard/zz.xml',ok=True));return self.last
    def entry(self,seconds=120):
        """Waits for the entry screen; '' when it came, or what is wrong."""
        for _ in range(seconds//4):
            bad=self.fault()
            if bad:return bad
            if ENTRY.search(self.screen()):return ''
            self.sleep(4)
        return 'no llega a la pantalla de entrar' if self.pid() else 'no se queda abierta'
    def install(self,apk,over=False):
        out=self.adb('install','-r',apk,timeout=300,ok=True)
        if 'Success' in out:return ''
        m=re.search(r'INSTALL_[A-Z_]+',out)
        if m and m[0] not in('INSTALL_FAILED_INSUFFICIENT_STORAGE',):return 'no se deja instalar'+(' encima de la anterior' if over else '')+' ('+m[0]+')'
        raise Device('install: '+out.strip()[-160:])
    def clean(self):self.adb('uninstall',self.p,ok=True);self.adb('logcat','-b','all','-c',ok=True)
    def tidy(self):
        """If the previous version closed by itself, its notice stays in front of everything: away with it, it is not about the new one."""
        for _ in range(4):
            if not STOPPED.search(str(self.screen())):return
            self.adb('shell','input','keyevent','4',ok=True);self.sleep(2)
    def use(self):
        """A minute of life: leaves and comes back, turns or moves with the remote, and nothing may close."""
        before=self.pid()
        if self.kind=='tv':
            for key in ('20','20','19','22','21','20','19'):self.adb('shell','input','keyevent',key,ok=True);self.sleep(.6)
        else:
            self.adb('shell','settings','put','system','accelerometer_rotation','0',ok=True)
            for turn in ('1','0'):self.adb('shell','settings','put','system','user_rotation',turn,ok=True);self.sleep(4)
        self.adb('shell','input','keyevent','3',ok=True);self.sleep(4);self.open()
        bad=self.entry(60)
        if bad:return bad+' al volver a ella'
        self.sleep(30)
        return self.fault() or ('' if self.pid()==before else 'se ha cerrado y vuelto a abrir sola')
def visit(app,apk,previous=None):
    """'' when the app is fine; what is wrong otherwise."""
    app.clean()
    if previous:
        if app.install(previous):previous=None # what fails here is not the new one
        else:app.open();app.sleep(20);app.adb('shell','am','force-stop',app.p,ok=True);app.tidy();app.adb('logcat','-b','all','-c',ok=True)
    bad=app.install(apk,over=bool(previous))
    if not bad:app.open();bad=app.entry() or app.use()
    if bad:print('--- '+Path(apk).name+': '+bad+'\n'+app.trace(),flush=True)
    return bad
def judge(new,old):
    """new/old: functions that visit. Only what fails twice in the new version and works in the previous one is its fault."""
    try:
        first=new()
        if not first:return {'result':'bien'}
        again=new()
        if not again:return {'result':'bien','note':'la primera vez: '+first}
        if old is None:return {'result':'mal','why':again}
        was=old()
        return {'result':'no','why':'la anterior también falla aquí: '+was} if was else {'result':'mal','why':again}
    except Device as e:return {'result':'no','why':'el aparato simulado falló ('+str(e)[:160]+')'}
def main():
    kind,name,folder,out=sys.argv[1],sys.argv[2],Path(sys.argv[3]),Path(sys.argv[4]);app=App(kind);new,old=folder/'nueva.apk',folder/'anterior.apk';start=time.time()
    r=judge(lambda:visit(app,new,old if old.exists() else None),(lambda:visit(app,old)) if old.exists() else None)
    r.update(kind=kind,device=name,code=int(sys.argv[5]) if len(sys.argv)>5 else 0,seconds=round(time.time()-start));out.write_text(json.dumps(r,ensure_ascii=False),encoding='utf8');print(json.dumps(r,ensure_ascii=False));print('pantalla:',app.last[:300])
if __name__=='__main__':main()
