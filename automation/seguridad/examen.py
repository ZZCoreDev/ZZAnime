"""30/12/2026 (Robin): examen de seguridad de cada semana, desde fuera y sin permiso, como lo haría un extraño. El guardián ya avisa
cuando CAMBIAN los permisos de la base; esto prueba que las puertas están cerradas de verdad. Pregunta a cada función y tabla con la
llave pública (la que lleva la web) y a las direcciones reservadas de los servidores. Nunca llama a lo que la base dice que está
abierto por error: solo lo apunta. No envía datos, no lee filas de nadie y aquí solo salen números: qué puerta es no se publica.
Usage: examen.py [--doors doors.json]   Env: DB_URL (or --doors, already read), GH_TOKEN and GITHUB_REPOSITORY for the warning."""
import argparse,datetime,json,os,re,subprocess,sys,time,urllib.error,urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'hourly'))
BASE='https://zavtyglqhcfriqnnukqw.supabase.co';KEY='sb_publishable_33FCU_W4f4gR3a69SygtDQ_j3sG1A-m' # public: it travels in the web and the apps
# Open on purpose to anybody (what the web and the apps read before signing in, and the base's own steps). All the others must refuse.
OPEN={'zz_editor_app_public','zz_editor_mirrors_public','zz_editor_title','zz_editor_image','zz_editor_wide_image','zz_editor_correction_image','zz_editor_run_schedule','zz_pre_request'}
EDITOR='https://zzanime-editor.zzcoredev.workers.dev'
RESERVED=[EDITOR+'/api/cloud/quota.json',EDITOR+'/api/cloud/fichas',EDITOR+'/api/catalogue-all',EDITOR+'/api/owner/portada',EDITOR+'/api/owner/ficha-datos','https://editor.zzanime.uk/api/catalogue-all','https://editor.zzanime.uk/api/owner/portada',
 'https://respaldo.zzanime.uk/owner/quota.json','https://respaldo.zzanime.uk/owner/cloud-runs.json']
EDGE=['device-link','account-recovery']
HEADERS={'content-security-policy':"default-src 'none'",'strict-transport-security':'max-age=','x-content-type-options':'nosniff','cross-origin-opener-policy':'same-origin'}
SECRET=re.compile(r'sb_secret_[A-Za-z0-9]|service_role|gh[pousr]_[A-Za-z0-9]{30}|github_pat_|-----BEGIN [A-Z ]*PRIVATE KEY')
WHAT={'funcion':'funciones de la base que contestan a cualquiera','tabla':'tablas que se dejan leer o escribir sin permiso','fila':'tablas sin protección por filas','cajon':'cajones de archivos abiertos','reservada':'direcciones reservadas que contestan sin permiso',
 'servicio':'servicios de cuentas que aceptan una petición vacía','cabecera':'protecciones de la web que faltan','llave':'llaves privadas a la vista en la web','editor':'puerta de entrada del editor sin candado'}
SQL="""select json_build_object('functions',(select json_agg(json_build_object('name',p.proname,'args',coalesce(p.proargnames[1:p.pronargs],'{}'),'anon',has_function_privilege('anon',p.oid,'execute')) order by p.proname)
  from pg_proc p where p.pronamespace='public'::regnamespace and p.prorettype not in('trigger'::regtype,'event_trigger'::regtype)),
 'tables',(select json_agg(json_build_object('name',c.relname,'rls',c.relrowsecurity or c.relkind in('v','m'),'anon',has_table_privilege('anon',c.oid,'select,insert,update,delete,truncate')) order by c.relname)
  from pg_class c where c.relnamespace='public'::regnamespace and c.relkind in('r','p','v','m','f')),'buckets',(select count(*) from storage.buckets where public))"""
def doors(url):
    out=subprocess.run(['psql',url,'-Atq','-v','ON_ERROR_STOP=1','-c',SQL],capture_output=True,text=True)
    if out.returncode:raise SystemExit('la base no contesta') # never its text: it could carry the address
    return json.loads(out.stdout)
class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None
OPENER=urllib.request.build_opener(_Stay())
def ask(url,body=None,headers=None,wait=time.sleep,opener=None):
    """(status, headers, text), or None when nobody answers after three tries."""
    for i in range(3):
        req=urllib.request.Request(url,data=None if body is None else json.dumps(body).encode(),headers={'User-Agent':'ZZAnime-Examen/1','Content-Type':'application/json','Cache-Control':'no-cache',**(headers or {})})
        try:
            with (opener or OPENER).open(req,timeout=20) as r:return r.status,{k.lower():v for k,v in r.headers.items()},r.read(4_000_000).decode('utf8','replace')
        except urllib.error.HTTPError as e:
            if e.code<500 and e.code!=429:return e.code,{k.lower():v for k,v in e.headers.items()},e.read(4000).decode('utf8','replace')
        except (urllib.error.URLError,OSError):pass
        if i<2:wait(5*(i+1))
    return None
def refused(answer,also=()):return answer[0] in(401,403,*also)
def exam(d,ask=ask):
    """{'asked':n,'unread':n,'open':[(kind,name)]}"""
    pub={'apikey':KEY};todo=[];found=[]
    def add(kind,name,url,good,body=None,headers=None):todo.append((kind,name,url,good,body,headers))
    allowed={f['name'] for f in d['functions'] if f['anon']}
    for f in d['functions']:
        if f['name'] in OPEN:continue
        # Those that the base lets anybody call (our servers use them with their own key) must refuse by themselves; the rest, at the door. All empty: nothing to act on.
        add('funcion',f['name'],BASE+'/rest/v1/rpc/'+f['name'],lambda a:refused(a) or a[0]==404 and 'PGRST202' in a[2],{k:None for k in f['args'] if k},pub)
    for t in d['tables']:
        if not t['rls']:found.append(('fila',t['name']))
        if t['anon']:found.append(('tabla',t['name']))
        add('tabla',t['name'],BASE+'/rest/v1/'+t['name']+'?select=*&limit=0',refused,None,pub)
    if d.get('buckets'):found.append(('cajon',str(d['buckets'])))
    for u in RESERVED:add('reservada',u,u,lambda a:refused(a,(404,)))
    for e in EDGE:add('servicio',e,BASE+'/functions/v1/'+e,lambda a:400<=a[0]<500,{},pub)
    add('editor','entrada','https://editor.zzanime.uk/',lambda a:refused(a) or a[0]==302 and '.cloudflareaccess.com/' in a[1].get('location',''))
    add('cabecera','https','http://zzanime.uk/',lambda a:a[0] in(301,308) and a[1].get('location','').startswith('https://zzanime.uk/'))
    for page in('https://zzanime.uk/','https://zzanime.uk/ver/'):add('cabecera',page,page,lambda a:a[0]==200 and all(v in a[1].get(k,'') for k,v in HEADERS.items()))
    for page in('https://zzanime.uk/','https://zzanime.uk/ver/ver.js'):add('llave',page,page,lambda a:a[0]==200 and not SECRET.search(a[2]))
    with ThreadPoolExecutor(4) as pool:answers=list(pool.map(lambda t:ask(t[2],t[4],t[5]),todo))
    unread=0
    for (kind,name,_,good,_,_),a in zip(todo,answers):
        if a is None:unread+=1
        elif not good(a):found.append((kind,name))
    return {'asked':len(todo)-unread,'unread':unread,'open':sorted(set(found)),'anon':len(allowed)}
def notice(r):
    kinds={}
    for k,_ in r['open']:kinds[k]=kinds.get(k,0)+1
    return '\n'.join('- %d %s'%(n,WHAT[k]) for k,n in sorted(kinds.items()))+'\n\nEl aviso es público, así que no dice cuáles son. Díselo a Claude: el mismo examen, hecho en el PC, sí las nombra.'
def main():
    p=argparse.ArgumentParser();p.add_argument('--doors');a=p.parse_args()
    d=json.loads(Path(a.doors).read_text(encoding='utf8')) if a.doors else doors(os.environ['DB_URL'])
    if len(d.get('functions') or [])<40 or len(d.get('tables') or [])<10:raise SystemExit('la base ha dado una lista incompleta')
    r=exam(d);print('Examen: %d puertas probadas, %d abiertas, %d sin contestar'%(r['asked'],len(r['open']),r['unread']))
    if a.doors:print(r['open']);return
    if r['unread']>5:raise SystemExit('demasiadas sin contestar')
    import health_watch as h
    print(h.sync(h.GitHub(os.environ['GITHUB_REPOSITORY'],os.environ['GH_TOKEN']),{'examen':(bool(r['open']),'El examen de seguridad ha encontrado algo abierto',notice(r) if r['open'] else '')},datetime.datetime.now(datetime.timezone.utc).timestamp()))
if __name__=='__main__':main()
