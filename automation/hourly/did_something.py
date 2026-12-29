"""30/12/2026 (Robin): a task that ends «well» without having done anything. On 29/12 the synopsis task finished green with 0
results and nobody would have noticed. The watchdog reads what each task itself wrote at the end of its last good run and
warns when it says «nothing» where there must always be something, when a count falls to less than half of what it used to
be, when a step failed inside a run that ended well, or when the task no longer says what it did. Only numbers leave here."""
import io,json,re,statistics,urllib.error,urllib.request,zipfile
MAX_LOG=30*1024*1024;SAMPLES=12;ENOUGH=4;ACCEPT=10
def n(text):return int(text)
# file: (name, bad runs in a row before warning, text where its own work starts ('' = whole log), line, what is wrong with it, counts that do not usually fall)
def fichas(m):
    if n(m['zero'])==0:return 'no ve ninguna ficha de «Episodio 0» (el editor no se las da)'
    if n(m['syn'])==0:return 'no encuentra ninguna sinopsis para los «Episodio 0»'
    return 'tenía %s fichas que buscar y no ha podido con ninguna'%m['of'] if n(m['of']) and not n(m['done']) else ''
def synopsis(m):return 'ha pedido %s sinopsis y han fallado todas'%m['asked'] if n(m['asked']) and n(m['failed'])>=n(m['asked']) else ''
def links(m):
    if not n(m['of']) or not n(m['links']):return 'no ha comprobado ningún enlace'
    return 'no ha sacado nada en claro de ninguno de los %s enlaces'%m['links'] if n(m['unknown'])>=n(m['links']) else ''
def zero(what,*keys):return lambda m:'' if all(n(m[k]) for k in keys) else what
RULES={
 'fichas.yml':('Datos que faltan en las fichas',2,'',r'looked (?P<done>\d+) of (?P<of>\d+) .*?episode 0 (?P<zero>\d+) with synopsis (?P<syn>\d+)',fichas,()),
 'synopsis-es.yml':('Sinopsis en español',2,'',r'"asked": (?P<asked>\d+), "translated": (?P<translated>\d+), "failed": (?P<failed>\d+)',synopsis,()),
 'manual-links.yml':('Enlaces de tus fichas',2,'',r'"of": (?P<of>\d+), "next": \d+, "links": (?P<links>\d+), "dead": \d+, "unknown": (?P<unknown>\d+)',links,('of',)),
 'catalogue-maintenance.yml':('Mantenimiento del catálogo',2,'',r'"stored": (?P<stored>\d+)',zero('no tiene ninguna serie guardada','stored'),('stored',)),
 'premieres.yml':('Próximos estrenos',3,'',r'(?P<shows>\d+) shows · (?P<first>\d+) premieres · (?P<number>\d+) with number',zero('no encuentra estrenos o no los reconoce','shows','number'),()),
 'listas.yml':('Series nuevas y en emisión',2,'',r'(?P<air>\d+) on the air · (?P<ended>\d+) finished · (?P<new>\d+) new · .*?(?P<failed>\d+) failed',zero('no ve ninguna serie en emisión','air'),('air',)),
 'supabase-backup.yml':('Copia de la base',2,'',r'(?P<ok>Ya hay copia de \d{8} |Copia \S+ con TLS verificado: \d+ bytes cifrados en \d+ trozos, [1-9]\d* tablas)',lambda m:'',()),
 'supabase-restore-test.yml':('Prueba de restaurar la copia',1,'',r'Copia restaurada de verdad: (?P<tables>\d+) tablas con todas sus filas, (?P<functions>\d+) funciones y (?P<rules>\d+) reglas',zero('la copia restaurada está vacía o le faltan piezas','tables','functions','rules'),('tables','functions')),
 'examen-seguridad.yml':('Examen de seguridad',1,'',r'Examen: (?P<asked>\d+) puertas probadas',zero('no prueba ninguna puerta','asked'),('asked',)),
 'gitlab-mirror.yml':('Copia de versiones en GitLab',2,'',r'(?P<ok>Subida a GitLab|Sin cambios \()[^\n]*TV \d+',lambda m:'',()),
 'guardian.yml':('Guardián',3,'',r'(?P<ok>Revisión terminada y entregada)',lambda m:'',()),
 'visita.yml':('Visitante de prueba',3,'',r'(?P<ok>aviso: \w+)',lambda m:'',()),
 'provider-hourly.yml':('Capítulos nuevos',6,'run.py --collect --publish',r'(?P<ok>"newsUnchanged": true|"realAppAccepted": true)',lambda m:'',()),
}
# Said by the task itself after its own work: each one, how many looks in a row.
SAID={
 'visita.yml':((r'No se ha podido mirar','no ha podido mirar la web'),),
 'provider-hourly.yml':((r'"portada": "(?:reintento|pocas)"','no consigue renovar la portada'),(r'"discord": "(?:red|http)"','no consigue avisar en Discord'),(r'"avisosWeb": "reintento"','no consigue mandar los avisos de la web'),
   (r'"\w+Error": "','una de sus partes falla y sigue sin ella')),
}
FAILED_STEP=re.compile(r'##\[error\]')
def clean(log):
    """Without the time in front of each line nor the commands that the log repeats (they carry the same words)."""
    return '\n'.join(x for x in (re.sub(r'^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ','',l) for l in log.splitlines()) if not x.startswith(('\x1b[36;1m','[command]')))
def judge(file,log):
    """(what is wrong or '', counts to remember) of one good run."""
    name,_,start,line,rule,keep=RULES[file];log=clean(log)
    if start:
        at=log.rfind(start)
        if at<0:return 'ya no dice qué ha hecho',{}
        log=log[at:]
    if FAILED_STEP.search(log):return 'una parte ha fallado por dentro aunque la tarea acabe bien',{}
    found=list(re.finditer(line,log))
    if not found:return 'ya no dice qué ha hecho',{}
    for text,why in SAID.get(file,()):
        if re.search(text,log):return why,{}
    m=found[-1].groupdict();return rule(m),{k:n(m[k]) for k in keep}
def remember(memory,file,run,why,counts):
    """One look at one run (never twice the same). Returns the text to warn with, or ''."""
    row=memory.setdefault(file,{});name,limit=RULES[file][:2]
    if row.get('run')==run:return row.get('say','')
    row['run']=run
    if not why:
        for k,v in counts.items():
            old=row.setdefault('counts',{}).setdefault(k,[]);usual=statistics.median(old) if len(old)>=ENOUGH else 0
            if usual and v<usual/2 and row.get('bad',0)<ACCEPT:why='solo ve %d y lo normal son %d'%(v,usual)
            elif usual and v<usual/2:row['counts'][k]=[v] # ten looks saying the same: that is what there is now
            else:row['counts'][k]=(old+[v])[-SAMPLES:]
    row['bad']=row.get('bad',0)+1 if why else 0;row['say']='%s: %s'%(name,why) if why and row['bad']>=limit else '';return row['say']
class _Blob(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None
def log_of(github,run,opener=None):
    """The whole log of a run. GitHub answers with the address of a file, asked for without our key."""
    req=urllib.request.Request(github.base+'/actions/runs/%d/logs'%run,headers={'Accept':'application/vnd.github+json','User-Agent':'ZZAnime-Vigia/1'});req.add_unredirected_header('Authorization','Bearer '+github.token)
    opener=opener or urllib.request.build_opener(_Blob())
    try:
        with opener.open(req,timeout=30) as r:data=r.read(MAX_LOG+1)
    except urllib.error.HTTPError as e:
        where=e.headers.get('Location','') if e.code in(301,302,307) else ''
        if not where.startswith('https://'):raise
        with opener.open(urllib.request.Request(where,headers={'User-Agent':'ZZAnime-Vigia/1'}),timeout=60) as r:data=r.read(MAX_LOG+1)
    if len(data)>MAX_LOG:raise ValueError('log too big')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        parts=[i for i in z.infolist() if '/' not in i.filename and i.filename.endswith('.txt')]
        if sum(i.file_size for i in parts)>4*MAX_LOG:raise ValueError('log too big')
        return '\n'.join(z.read(i).decode('utf8','replace') for i in sorted(parts,key=lambda i:i.filename))
def look(github,memory,read=log_of):
    """Lines to warn about, reading only the runs not seen yet. What cannot be read now is left for the next hour."""
    lines=[]
    for file in RULES:
        old=memory.get(file,{})
        try:
            rows=github.call('GET','/actions/workflows/%s/runs?status=success&per_page=1'%file)['workflow_runs']
            if rows and rows[0]['id']!=old.get('run'):why,counts=judge(file,read(github,rows[0]['id']));say=remember(memory,file,rows[0]['id'],why,counts)
            else:say=old.get('say','')
        except (urllib.error.URLError,OSError,ValueError,KeyError,TypeError,zipfile.BadZipFile):say=old.get('say','')
        if say:lines.append('- '+say)
    return lines
