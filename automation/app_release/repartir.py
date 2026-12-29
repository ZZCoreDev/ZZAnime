"""29/12/2026 (Robin): freno al publicar apps. Una versión nueva sale primero para una parte de los aparatos (`rollout` en su
manifiesto) y esta tarea, cada media hora, decide: se abre a todos si nadie avisa de cierres, o se para sola y vuelve a estar la
anterior (guardada en «anteriores»). Nunca decide a ciegas: si no puede leer los cierres, falla y no toca nada.
Env: ZZ_EDITOR_CLOUD_KEY (cierres por versión), DB_URL (cuántos aparatos la tienen; el número no se imprime), ORDEN y APP a mano."""
import json,os,re,subprocess,sys,tempfile,urllib.request
from datetime import datetime,timezone
from pathlib import Path
import publish_app as p
WAIT,LONG,DEVICES,CRASHES=6,24,2,2
TRIES,GAP=3,90 # the tester: how many times for one version, and minutes between them
def decide(share,hours,crashes,devices,tested='bien'):
    if share>=1:return 'abierta'
    if crashes>=CRASHES or tested=='mal':return 'parar'
    if hours>=LONG or hours>=WAIT and not crashes and devices>=DEVICES and tested=='bien':return 'abrir'
    return 'esperar'
def crash_count(kind,code):
    app=('t' if kind=='tv' else 'm')+str(code)
    req=urllib.request.Request('https://editor.zzanime.uk/api/cloud/cierres/'+app,headers={'X-ZZ-Cloud':os.environ['ZZ_EDITOR_CLOUD_KEY'],'User-Agent':'ZZAnime-Repartir/1'})
    with urllib.request.urlopen(req,timeout=30) as r:x=json.loads(r.read(4096))
    if x.get('schema')!=1 or x.get('app')!=app or type(x.get('n')) is not int or x['n']<0:raise ValueError('respuesta de cierres no válida')
    return x['n']
def tests():
    """30/12/2026: what the tester of simulated devices left written (branch aparatos). {} when it cannot be read: then nothing is stopped
    for it, and the version only opens after the long wait."""
    try:x=json.loads(p.run('gh','api','repos/'+p.REPO+'/contents/aparatos.json?ref=aparatos','-H','Accept: application/vnd.github.raw'));return x if x.get('schema')==1 else {}
    except Exception:return {}
def tested(x,kind,code):
    row=x.get(kind) or {};return row.get('result','') if row.get('code')==code else ''
def ask_tester(x,codes,now):
    """Starts the tester when a published version has no answer yet: three tries at most, and never two at once."""
    if all((x.get(k) or {}).get('code')==c and (x[k].get('result') in('bien','mal') or x[k].get('tries',0)>=TRIES) for k,c in codes.items()):return False
    last=p.api('repos/'+p.REPO+'/actions/workflows/probar-apps.yml/runs?per_page=1')['workflow_runs']
    if last and (now-datetime.fromisoformat(last[0]['created_at'].replace('Z','+00:00'))).total_seconds()<GAP*60:return False
    p.run('gh','workflow','run','probar-apps.yml','--repo',p.REPO);return True
def device_count(kind,code):
    if kind not in p.KINDS or type(code) is not int:raise ValueError('versión')
    sql=f"select count(*) from public.app_session_devices where kind='{kind}' and substring(app_version from '[(]([0-9]{{1,6}})[)]')='{code}'"
    return int(p.run('psql',os.environ['DB_URL'],'-Atq','-v','ON_ERROR_STOP=1','-c',sql).strip())
def replace(names,out,work,seen):
    """Same steps as a publication: .pending copies, checked, and then renamed one by one."""
    if ids()!=seen:raise RuntimeError('la publicación cambió mientras tanto')
    staging=work/'staging';staging.mkdir()
    for n in names:(staging/(n+'.pending')).write_bytes((out/n).read_bytes())
    p.run('gh','release','upload',p.TAG,'--repo',p.REPO,'--clobber',*[staging/(n+'.pending') for n in names])
    by={x['name']:x for x in p.api('repos/'+p.REPO+'/releases/tags/'+p.TAG)['assets']}
    p.promote(names,by,work)
    if not p.same_as(names,out,work/'published'):raise RuntimeError('lo publicado no coincide')
def ids():return {x['name']:x['id'] for x in p.api('repos/'+p.REPO+'/releases/tags/'+p.TAG)['assets'] if not x['name'].endswith('.pending')}
def dump(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def open_all(kind,now_file,manifest,work,seen):
    out=work/'new';out.mkdir();data=dict(manifest);data.pop('rollout',None);data.pop('rolloutAt',None);name=p.KINDS[kind]['manifest'];dump(out/name,data)
    replace([name],out,work,seen)
def stop(kind,manifest,work,seen):
    """The previous version back, for everybody (also by hand and on the web); its number is never used again (`stopped`)."""
    k=p.KINDS[kind];code=manifest['versionCode'];keep=work/'keep';keep.mkdir();out=work/'new';out.mkdir()
    assets=[x['name'] for x in p.api('repos/'+p.REPO+'/releases/tags/'+p.BACKUP)['assets']]
    olds=sorted((int(m[1]) for n in assets if (m:=re.fullmatch(kind+r'-(\d+)\.json',n)) and int(m[1])<code and f'{kind}-{m[1]}.apk' in assets),reverse=True)
    if not olds:
        dump(out/k['manifest'],{**manifest,'rollout':0})
        replace([k['manifest']],out,work,seen);return 0
    old=olds[0]
    for ext in ('apk','json'):p.run('gh','release','download',p.BACKUP,'--repo',p.REPO,'--dir',keep,'--pattern',f'{kind}-{old}.{ext}')
    back=json.loads((keep/f'{kind}-{old}.json').read_text(encoding='utf-8'));apk=keep/f'{kind}-{old}.apk'
    if back.get('versionCode')!=old or p.sha(apk)!=back.get('sha256'):raise RuntimeError('la copia anterior no coincide con su manifiesto')
    back.pop('rollout',None);back.pop('rolloutAt',None);back['stopped']=max(code,manifest.get('stopped',0));(out/k['names'][0]).write_bytes(apk.read_bytes());dump(out/k['manifest'],back)
    replace(k['names']+[k['manifest']],out,work,seen);return old
def tell(kind,code,old,test=False):
    if test:return # the tester opens its own notice, with what it saw
    title=f"{p.KINDS[kind]['label']} {code}: parada sola por cierres"
    if any(x['title']==title for x in p.api('repos/'+p.REPO+'/issues?state=open&per_page=100')):return
    p.run('gh','issue','create','--repo',p.REPO,'--title',title,'--body',(f'La app se cerraba sola en los primeros aparatos y ya no se ofrece a nadie más. Vuelve a estar la {old}.' if old else 'La app se cerraba sola en los primeros aparatos y ya no se ofrece a nadie más.')+'\n\nEl detalle está en el editor, en Actividad → Cierres de la app. Quien ya la tenía la conserva hasta que salga la siguiente.')
def one(kind,order='',now=None,seen_by=None,codes=None):
    k=p.KINDS[kind];work=Path(tempfile.mkdtemp(prefix='repartir-'));before=work/'before';before.mkdir();seen=ids()
    p.run('gh','release','download',p.TAG,'--repo',p.REPO,'--dir',before,'--pattern',k['manifest']);file=before/k['manifest'];m=json.loads(file.read_text(encoding='utf-8'))
    share,code=float(m.get('rollout',1)),m['versionCode'];test=tested(seen_by or {},kind,code)
    if codes is not None and share>0:codes[kind]=code
    if share>=1 and (order!='parar' or m.get('stopped')):return 'abierta'
    if share<=0 and not order:return 'parada'
    at=datetime.fromisoformat(str(m.get('rolloutAt','2000-01-01T00:00:00+00:00')).replace('Z','+00:00'));hours=((now or datetime.now(timezone.utc))-at).total_seconds()/3600
    what=order or decide(share,hours,crash_count(kind,code),device_count(kind,code),test)
    if what=='abrir':open_all(kind,file,m,work,seen)
    elif what=='parar':tell(kind,code,stop(kind,m,work,seen),not order and test=='mal')
    if what in ('abrir','parar'):
        p.summary(f"### {k['label']} {code}: "+('abierta a todos' if what=='abrir' else 'parada'))
        try:p.run('gh','workflow','run','gitlab-mirror.yml','--repo',p.REPO)
        except Exception:print('La copia de GitLab saldrá a su hora.')
    return what
def main():
    order,only=os.environ.get('ORDEN',''),os.environ.get('APP','');bad=0;seen_by,codes=tests(),{}
    if order not in ('','abrir','parar') or only not in ('','tv','mobile') or order and not only:p.fail('orden no válida')
    for kind in ([only] if only else list(p.KINDS)):
        try:print(p.KINDS[kind]['label']+': '+one(kind,order,None,seen_by,codes))
        except Exception as e:bad=1;print(p.KINDS[kind]['label']+': NO SE PUDO ('+type(e).__name__+'); no se abre a más gente') # never the key or the address of the database
    try:
        if codes and ask_tester(seen_by,codes,datetime.now(timezone.utc)):print('Probador de aparatos: en marcha')
    except Exception:print('El probador se pedirá en la próxima vuelta.')
    sys.exit(bad)
if __name__=='__main__':main()
