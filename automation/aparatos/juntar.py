"""30/12/2026 (Robin): qué aparatos simulados toca encender y qué ha salido.
juntar.py plan <memoria.json> <salida>       → deja en <salida> (GITHUB_OUTPUT) la lista de aparatos; vacía si no hay nada nuevo.
juntar.py fin <memoria.json> <carpeta de resultados>  → actualiza la memoria y abre o cierra el aviso."""
import datetime,json,os,sys
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parent.parent/d) for d in('app_release','hourly')]
import publish_app as p
TRIES=3
# Android 9 and not 8: on the simulated 8.0 the system itself falls (its own graphics and browser, native), with any version of ours.
DEVICES={'mobile':[('Móvil nuevo','system-images;android-34;google_apis;x86_64','pixel_6'),('Móvil antiguo','system-images;android-26;google_apis;x86_64','pixel')],
 'tv':[('Tele nueva','system-images;android-34;android-tv;x86','tv_1080p'),('Tele antigua','system-images;android-26;android-tv;x86','tv_1080p')]}
def load(path):
    try:x=json.loads(Path(path).read_text(encoding='utf8'));return x if x.get('schema')==1 else {'schema':1}
    except (OSError,ValueError):return {'schema':1}
def plan(memory,published,olds,only=''):
    """published {kind: code}; olds [asset names]. [{kind,code,old,name,image,model}] of what still has no answer (or of the one asked for)."""
    out=[]
    for kind,code in published.items():
        row=memory.get(kind) or {}
        if only and kind!=only or not only and row.get('code')==code and (row.get('result') in('bien','mal') or row.get('tries',0)>=TRIES):continue
        codes=[int(n[len(kind)+1:-4]) for n in olds if n.startswith(kind+'-') and n.endswith('.apk') and n[len(kind)+1:-4].isdigit()]
        old=max((c for c in codes if c<code),default=0)
        out+=[{'kind':kind,'code':code,'old':old,'name':n,'image':i,'model':m} for n,i,m in DEVICES[kind]]
    return out
def verdict(rows):
    """One bad device is enough; all of them have to be looked at to say «bien»."""
    got=[r.get('result') for r in rows];return 'mal' if 'mal' in got else 'bien' if got and all(g=='bien' for g in got) else 'no'
def join(memory,asked,results,at):
    """asked: the plan. A device that left nothing written counts as not looked at."""
    memory=dict(memory)
    for kind in {a['kind'] for a in asked}:
        rows=[]
        for a in (a for a in asked if a['kind']==kind):
            r=next((r for r in results if r.get('kind')==kind and r.get('device')==a['name'] and r.get('code')==a['code']),{})
            rows.append({'device':a['name'],'result':r.get('result') if r.get('result') in('bien','mal') else 'no',**({'why':str(r.get('why') or r.get('note'))[:200]} if r.get('why') or r.get('note') else {})})
        code=next(a['code'] for a in asked if a['kind']==kind);was=memory.get(kind) or {}
        memory[kind]={'code':code,'at':at,'tries':(was.get('tries',0) if was.get('code')==code else 0)+1,'result':verdict(rows),'devices':rows}
    return memory
def notice(memory):
    out=[]
    for kind,label in (('mobile','Móvil'),('tv','TV')):
        row=memory.get(kind) or {}
        if row.get('result')=='mal':out+=[f"- {label} {row['code']}, en «{d['device']}»: {d.get('why','falla')}" for d in row['devices'] if d['result']=='mal']
    return '\n'.join(out)
def main():
    what,file=sys.argv[1],sys.argv[2];memory=load(file)
    if what=='plan':
        import tempfile
        d=Path(tempfile.mkdtemp());assets=[x['name'] for x in p.api('repos/'+p.REPO+'/releases/tags/'+p.BACKUP)['assets']];codes={}
        for kind,k in p.KINDS.items():
            p.run('gh','release','download',p.TAG,'--repo',p.REPO,'--dir',d,'--pattern',k['manifest']);m=json.loads((d/k['manifest']).read_text(encoding='utf8'))
            if float(m.get('rollout',1))>0:codes[kind]=m['versionCode']
        only=os.environ.get('APP','')
        if only not in('','mobile','tv'):raise SystemExit('app desconocida')
        rows=plan(memory,codes,assets,only);print('Aparatos que tocan:',len(rows))
        with open(sys.argv[3],'a',encoding='utf8') as f:f.write('aparatos='+json.dumps(rows,ensure_ascii=False)+'\n')
        return
    asked=json.loads(os.environ['APARATOS']);results=[]
    for f in Path(sys.argv[3]).rglob('*.json'):
        try:results.append(json.loads(f.read_text(encoding='utf8')))
        except ValueError:pass
    now=datetime.datetime.now(datetime.timezone.utc);memory=join(memory,asked,results,int(now.timestamp()*1000));Path(file).write_text(json.dumps(memory,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    for kind in sorted({a['kind'] for a in asked}):p.summary(f"### {kind} {memory[kind]['code']}: {memory[kind]['result']}");print(kind,memory[kind]['code'],memory[kind]['result'],[(d['device'],d['result'],d.get('why','')) for d in memory[kind]['devices']])
    import health_watch as h
    text=notice(memory);print(h.sync(h.GitHub(p.REPO,os.environ['GH_TOKEN']),{'probador':(bool(text),'Una app publicada falla al abrirla en un aparato de prueba',text+'\n\nLa versión anterior sí funciona en ese mismo aparato. Si la nueva se estaba repartiendo, se para sola y vuelve la anterior.')},now.timestamp()))
if __name__=='__main__':main()
