"""Fase 2: qué imagen corresponde a cada capítulo, sin red. Ante la duda no se usa la fuente. → plan.json {slug:{n:[[fuente,url],…]}}"""
import json,re,sqlite3,collections,datetime,difflib
def titulo(t):
    t=re.sub(r'^\s*(?:episode|ep\.?|episodio)\s*\d+(?:\.\d+)?\s*[-–:]?\s*','',str(t or ''),flags=re.I);return re.sub(r'[^a-z0-9]','',t.lower())
def numero(t):
    m=re.match(r'\s*(?:episode|ep\.?)\s*(\d+)(?!\.?\d)',str(t or ''),re.I);return int(m[1]) if m else None
def parecido(a,b):
    return 1 if min(len(a),len(b))>5 and (a in b or b in a) else difflib.SequenceMatcher(None,a,b).ratio()
def oficiales(al,jk,ep,compartida):
    """{n:(url,título)} de AniList. OJO: en muchas segundas temporadas AniList trae los capítulos de la PRIMERA con su número.
    Por eso el título manda: vale el capítulo cuyo título coincide con el que Kitsu da a ESTA temporada. Sin títulos que comparar solo se acepta
    una lista que no comparte ninguna otra ficha y que cuadra entera con el número de capítulos."""
    E=[(numero(x.get('title')),titulo(x.get('title')),x['thumbnail'],x['title']) for x in al.get('streamingEpisodes') or []]
    K={n:titulo(t) for n,_,t,_,_ in ep or [] if n and n in jk};K={n:t for n,t in K.items() if len(t)>3 and not re.fullmatch(r'(episode|capitulo)?\d+',t)}
    if not E:return {},''
    out={};comp=ig=0
    for n,t in K.items(): # por título, sea cual sea su número; si dos se parecen igual, ninguno
        c=sorted(((parecido(t,x[1]) if x[0]==n else difflib.SequenceMatcher(None,t,x[1]).ratio()-.06,x) for x in E if len(x[1])>3),key=lambda z:-z[0]) # con otro número se exige casi igual
        if c and c[0][0]>=.82 and (len(c)<2 or c[1][0]<c[0][0]-.05):out[n]=(c[0][1][2],c[0][1][3])
        mismo=[x for x in E if x[0]==n and len(x[1])>3]
        if mismo:comp+=1;ig+=max(parecido(t,x[1]) for x in mismo)>=.82
    if len(set(u for u,_ in out.values()))<len(out):out={n:v for n,v in out.items() if sum(v[0]==w[0] for w in out.values())==1}
    N=collections.Counter(x[0] for x in E);porn={x[0]:(x[2],x[3]) for x in E if x[0] in jk and N[x[0]]==1};tot=al.get('episodes')
    if comp>=3 and ig/comp>=.7: # la numeración es la buena: entran también los de título traducido de otra forma
        for n,v in porn.items():out.setdefault(n,v)
        return out,''
    if comp<3 and not compartida and tot and len(E)==tot and set(porn)==set(range(1,tot+1)):return porn,''
    return out,'' if out else 'lista oficial de otra temporada o sin confirmar'
def cuadra(al,jk):
    """El recuento de capítulos de nuestra serie y el de la ficha deben ser el mismo (o ir por debajo si está en emisión)."""
    tot=al.get('episodes');m=max(jk)
    if not tot:return al.get('status')=='RELEASING'
    return m==tot if al.get('status')=='FINISHED' else m<=tot
def fecha(d):
    try:return datetime.date(d['year'],d['month'],d['day'])
    except Exception:return None
def de_kitsu(ep,al,jk,of):
    E=collections.defaultdict(list)
    for n,s,t,f,u in ep or []:
        if n and u:E[n].append((u,t,f))
    E={n:v[0] for n,v in E.items() if len(v)==1 and n in jk}
    if not E:return {},'sin imágenes'
    # 1) títulos contra los oficiales, capítulo a capítulo
    iguales=distintos=0
    for n,(u,t,f) in E.items():
        if n in of:
            a,b=titulo(t),titulo(of[n][1])
            if len(a)>3 and len(b)>3:
                if a==b or a in b or b in a:iguales+=1
                else:
                    otro=any(titulo(x[1])==b for m,x in E.items() if m!=n)
                    distintos+=otro # el mismo título está en OTRO número: numeración corrida
    if distintos>max(0,iguales//10):return {},'títulos corridos'
    # 2) fecha de estreno
    ini=fecha(al.get('startDate') or {});prim=E.get(1) or None
    if ini and prim and prim[2]:
        dias=abs((datetime.date.fromisoformat(prim[2])-ini).days)
        if dias>21 and not iguales:return {},'estreno distinto'
    m=max(n for n,*_ in ep if n)
    if m>max(jk)+1 and al.get('status')=='FINISHED' and not iguales:return {},'más capítulos que la serie'
    return E,''
def capitulos():
    por=collections.defaultdict(set)
    for u in json.load(open('../jk-copia/sent.json',encoding='utf-8')):
        m=re.fullmatch(r'https://jkanime\.net/([^/]+)/(\d+)/',u)
        if m and int(m[2])>0:por[m[1]].add(int(m[2]))
    return por
if __name__=='__main__':
    S=json.load(open('series.json',encoding='utf-8'));db=sqlite3.connect('datos.sqlite');AL={i:json.loads(j) for i,j in db.execute('select id,j from al')};EP={i:json.loads(j) for i,j in db.execute('select id,j from ep')}
    C=capitulos();plan={};T=collections.Counter();mot=collections.Counter();malas=collections.defaultdict(list);usos=collections.Counter(v['id'] for v in S.values())
    LISTA=collections.defaultdict(set)
    for i,a in AL.items():
        for x in (a or {}).get('streamingEpisodes') or []:LISTA[x['thumbnail']].add(i)
    for s,v in S.items():
        al=AL.get(v['id']);jk=C.get(s)
        if not al or not jk or v['id'] not in EP:continue
        T['series']+=1;T['caps']+=len(jk)
        if usos[v['id']]>1:mot['ficha compartida']+=len(jk);malas['ficha compartida'].append(s);continue
        if not cuadra(al,jk):mot['recuento distinto']+=len(jk);malas['recuento distinto'].append((s,max(jk),al.get('episodes'),al.get('status')));continue
        of,q=oficiales(al,jk,EP[v['id']],any(len(LISTA[x['thumbnail']])>1 for x in al.get('streamingEpisodes') or []))
        if q:malas[q].append(s);mot[q]+=len(jk)
        ki,q=de_kitsu(EP[v['id']],al,jk,of)
        if q:malas[q].append(s);mot[q]+=len(jk)
        p={}
        for n in sorted(set(of)|set(ki)):p[n]=([['oficial',of[n][0]]] if n in of else [])+([['kitsu',ki[n][0]]] if n in ki else [])
        plan[s]=p;T['oficial']+=len(of);T['kitsu']+=len(set(ki)-set(of));T['con']+=len(p)
    json.dump(plan,open('plan.json','w'));print(dict(T));print('capítulos de series descartadas:',dict(mot))
    for k,v in malas.items():print(k,len(v),v[:14])
