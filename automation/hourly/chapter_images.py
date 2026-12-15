"""15/12/2026 (Robin): cada capítulo nuevo guarda su propia imagen, en la nube y sin PC.

Oficial de AniList (confirmada por título) → Kitsu → la mejor escena que enseña su servidor de vídeo (chapter_frames.py). Si aún no hay, la web enseña la portada y se vuelve a probar: al salir, a las 6 h y luego
una vez al día hasta 14 días. La lista de capítulos nuevos es la
que ya lleva run.py (observations.json, newsSeen).
Estado: chapter-images.json y chapter-images/<serie>/<n>.webp (320x180). Se publica aparte, en el Worker zzanime-capitulos-nuevos, como mucho
cada 30 min. Si algo falla, la vuelta de capítulos no se entera.
Las que Robin cambia en el editor (o «usar la portada») se recogen en la siguiente vuelta, van en «propias» y mandan sobre todo.
  chapter_images.py --pending   código 0 si hay algo que hacer (solo biblioteca estándar)
  chapter_images.py             busca y guarda (abre imágenes de fuera: sin ningún secreto en su entorno)
  chapter_images.py --publish   solo publica lo guardado (CLOUDFLARE_API_TOKEN)
"""
import datetime, gzip, hashlib, http.client, io, json, os, pathlib, re, subprocess, sys, tempfile, time, urllib.parse, urllib.request
HERE = pathlib.Path(__file__).resolve().parent
EP = re.compile(r'^https://jkanime\.net/([A-Za-z0-9_-]{1,150})/([1-9][0-9]{0,4})/$')
HOSTS = re.compile(r'^https://(?:media\.kitsu\.(?:app|io)|img1\.ak\.crunchyroll\.com)/')
SOURCES = ('oficial', 'kitsu', 'streamtape', 'mp4upload', 'voe', 'mixdrop')
DAYS, PER_RUN, EVERY, KEEP_DAYS = 14, 8, 30 * 60, 120
WORKER, HOST, ACCOUNT = 'zzanime-capitulos-nuevos', 'nuevos.zzanime.uk', '3407d07c06229321d34863cf0fdac02d'

NET = (OSError, ValueError, http.client.HTTPException)
class Safe(urllib.request.HTTPRedirectHandler):
    """Un servidor de fuera no puede mandarnos a otra cosa que una web https normal (nada de direcciones internas)."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not re.match(r'^https://(?:[a-z0-9-]+\.)+[a-z]{2,15}/', newurl, re.I): raise ValueError('redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)
OPEN = urllib.request.build_opener(Safe).open

def read(path, default):
    try: return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError): return default
def save(path, value):
    t = path.with_suffix('.tmp'); t.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True), encoding='utf-8'); t.replace(path)

def due(item, now):
    """¿Toca probar ya este capítulo?"""
    if item.get('source') or now - item['seen'] > DAYS * 86400: return False
    n, last = item.get('tries', 0), item.get('last', 0)
    return n == 0 or now - last >= (6 * 3600 if n == 1 else 86400)

OWN = 'https://editor.zzanime.uk/api/capitulos/'
def own_list(get=None):
    """Lo elegido a mano en el editor: {'serie/n': sha256 o ''}; None si no responde (se queda lo que había)."""
    try:
        with OPEN(urllib.request.Request(OWN + 'propias.json', headers={'User-Agent': 'ZZAnimeCloud/1.0'}), timeout=15) as r: d = json.loads(r.read(2_000_000))
        if d.get('schema') != 1: return None
        return {f'{s}/{n}': h for s, v in d['series'].items() for n, h in v.items() if EP.match(f'https://jkanime.net/{s}/{n}/') and re.fullmatch(r'(?:[a-f0-9]{64})?', h)}
    except (*NET, KeyError, AttributeError): return None
def own_file(key, sha):
    s, n = key.split('/')
    try:
        with OPEN(urllib.request.Request(f'{OWN}{s}/{n}-{sha}', headers={'User-Agent': 'ZZAnimeCloud/1.0'}), timeout=20) as r: b = r.read(300_000)
        return b if hashlib.sha256(b).hexdigest() == sha else None
    except NET: return None
def take_own(data, state, wanted, get=own_file):
    """Baja solo las nuevas y las rehace en WebP 640x360. state['own'] = {'serie/n': [sha elegida, sha publicada]}."""
    if wanted is None: return 0
    from PIL import Image, ImageOps
    own = state.setdefault('own', {}); changed = 0
    for key in [k for k in own if k not in wanted]:
        (data / 'chapter-images-own' / (key + '.webp')).unlink(missing_ok=True); del own[key]; changed += 1
    for key, sha in wanted.items():
        if key in own and own[key][0] == sha: continue
        if not sha: own[key] = ['', '']; changed += 1; continue
        raw = get(key, sha)
        if not raw: continue
        try:
            import chapter_filter as cf
            im = cf.abre(raw); b = io.BytesIO(); ImageOps.fit(im.convert('RGB'), (640, 360), Image.LANCZOS).save(b, 'WEBP', quality=82, method=6)
        except Exception: continue
        f = data / 'chapter-images-own' / (key + '.webp'); f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b.getvalue())
        own[key] = [sha, hashlib.sha256(b.getvalue()).hexdigest()]; changed += 1
    state['ownTry'] = int(time.time()) if own_changed(state, wanted) else 0  # si alguna no baja, se reintenta cada media hora
    if changed: state['dirty'] = True; state['published'] = 0  # lo que cambia Robin no espera la media hora
    return changed
def own_changed(state, wanted): return wanted is not None and wanted != {k: v[0] for k, v in state.get('own', {}).items()}

def stamp(text):
    try: return int(datetime.datetime.fromisoformat(str(text).replace('Z', '+00:00')).timestamp())
    except ValueError: return 0
def merge_seen(state, seen, now):
    for url, at in seen.items():
        at = stamp(at)
        if EP.match(url) and url not in state['items'] and 0 <= now - at + 3600 and now - at < DAYS * 86400: state['items'][url] = {'seen': at}
    for url in [u for u, x in state['items'].items() if now - x['seen'] > KEEP_DAYS * 86400 or (not x.get('source') and now - x['seen'] > (DAYS + 2) * 86400)]:
        del state['items'][url]
    return state

def fetch(url, data=None, limit=8_000_000):
    if data is None and not url.startswith('https://kitsu.io/api/edge/') and not HOSTS.match(url): return None
    h = {'User-Agent': 'Mozilla/5.0', 'Accept': '*/*' if data is None and 'kitsu.io/api' not in url else 'application/json' if data else 'application/vnd.api+json', 'Content-Type': 'application/json'}
    try:
        time.sleep(.5)
        with OPEN(urllib.request.Request(urllib.parse.quote(url, safe=':/?&=%+,;@~'), data=data, headers=h), timeout=20) as r: b = r.read(limit + 1)
        return b if len(b) <= limit else None
    except NET: return None

def lookup(anilist_id, numbers, get=fetch):
    """{n: [(fuente, url)]} confirmadas para esta temporada; vacío si hay dudas."""
    import chapter_match as cm
    q = {'query': 'query($i:Int){Media(id:$i,type:ANIME){id status episodes startDate{year month day} streamingEpisodes{title thumbnail}}}', 'variables': {'i': anilist_id}}
    try: al = json.loads(get('https://graphql.anilist.co', json.dumps(q).encode()) or b'{}')['data']['Media']
    except (KeyError, TypeError, ValueError): return {}
    if not al or al.get('episodes') and max(numbers) > al['episodes']: return {}  # numeración de otra temporada
    ep = []
    try:
        m = json.loads(get('https://kitsu.io/api/edge/mappings?' + urllib.parse.urlencode({'filter[externalSite]': 'anilist/anime', 'filter[externalId]': anilist_id, 'include': 'item'})) or b'{}')
        kid = next(x['id'] for x in m.get('included', []) if x['type'] == 'anime')
        for off in range(0, 100, 20):
            d = json.loads(get(f'https://kitsu.io/api/edge/anime/{int(kid)}/episodes?' + urllib.parse.urlencode({'page[limit]': 20, 'page[offset]': off, 'sort': '-number'})) or b'{}').get('data') or []
            for x in d:
                a = x['attributes']; ep.append([a.get('number'), a.get('seasonNumber'), a.get('canonicalTitle'), a.get('airdate'), (a.get('thumbnail') or {}).get('original')])
            if len(d) < 20: break
    except (StopIteration, KeyError, TypeError, ValueError): pass
    of, _ = cm.oficiales(al, numbers, ep, True)
    ki, _ = cm.de_kitsu(ep, al, numbers, of) if ep else ({}, '')
    out = {}
    for n, v in of.items(): out.setdefault(n, []).append(('oficial', v[0]))
    for n, v in ki.items(): out.setdefault(n, []).append(('kitsu', v[0]))
    return out

def web(url):
    """Página pública o imagen de un servidor de vídeo. Solo https y sin puertos raros; no lleva ninguna llave."""
    if not re.match(r'^https://[a-z0-9.-]+\.[a-z]{2,15}/[^\s]*$', url): return None
    try:
        time.sleep(1)
        q = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0 Safari/537.36'})
        with OPEN(q, timeout=20) as r: return r.read(4_000_000)
    except NET: return None

def links(data, url):
    """Direcciones de reproductor ya comprobadas de ese capítulo."""
    if (data / 'links.json').exists(): return read(data / 'links.json', {}).get(url, [])
    name = hashlib.sha256((url.rsplit('/', 2)[0] + '/').encode()).hexdigest(); out = []
    for root in ('', 'voe-state', 'jk-news-state', 'extra-state'):
        for f in (data / root / 'series-state').glob(name + '*'):
            try:
                b = f.read_bytes(); b = gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b; ep = (json.loads(b).get('episodes') or {}).get(url)
            except (OSError, ValueError, EOFError): continue
            out += re.findall(r'https://[^"\\\s]+', json.dumps(ep)) if ep else []
    return list(dict.fromkeys(out))

def picture(raw, source):
    """WebP 320x180 si la imagen vale, o None."""
    import chapter_filter as cf
    try: im = cf.abre(raw)
    except Exception: return None
    if im.width < 300: return None
    zone, _, why = cf.elegir(im, True)
    if why: return None
    b = io.BytesIO(); cf.encuadre(im, zona=zone).save(b, 'WEBP', quality=80, method=6); return b.getvalue()

def work(data, now, get=fetch, page=web, wanted=None, own=own_file):
    state = merge_seen(read(data / 'chapter-images.json', {'items': {}}), read(data / 'observations.json', {}).get('newsSeen', {}), now)
    ids = read(HERE / 'chapter-anilist.json', {}); changed = 0; cache = {}; top = {}
    for url in state['items']:
        m = EP.match(url); top[m[1]] = max(top.get(m[1], 0), int(m[2]))
    for url in [u for u, x in sorted(state['items'].items(), key=lambda z: (z[1].get('last', 0), -z[1]['seen'])) if due(x, now)][:PER_RUN]:
        item = state['items'][url]; slug, n = EP.match(url).groups(); n = int(n)
        if slug not in cache:
            cache[slug] = lookup(ids[slug], set(range(1, top[slug] + 1)), get) if slug in ids else {}
        for source, src in cache[slug].get(n, []):
            raw = get(src); pic = raw and picture(raw, source)
            if not pic: continue
            f = data / 'chapter-images' / slug / f'{n}.webp'; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(pic)
            item['source'] = source; item['sha'] = hashlib.sha256(pic).hexdigest(); changed += 1; break
        if not item.get('source'):
            import chapter_frames as fr
            source, im = fr.frame(page, links(data, url))
            if im:
                import chapter_filter as cf
                b = io.BytesIO(); cf.encuadre(im).save(b, 'WEBP', quality=80, method=6); pic = b.getvalue()
                f = data / 'chapter-images' / slug / f'{n}.webp'; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(pic)
                item['source'] = source; item['sha'] = hashlib.sha256(pic).hexdigest(); changed += 1
        item['tries'] = item.get('tries', 0) + 1; item['last'] = now
    if changed: state['dirty'] = True
    changed += take_own(data, state, wanted, own)
    save(data / 'chapter-images.json', state); return state, changed

def webp(path, limit):
    """Bytes de un WebP normal (ni enlace ni otra cosa) o None."""
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit: return None
    b = path.read_bytes(); return b if b[:4] == b'RIFF' and b[8:12] == b'WEBP' else None
def export(data, box, now):
    """Copia a la caja aislada solo lo imprescindible: el estado, los capítulos vistos y los enlaces de los que tocan."""
    seen = {'newsSeen': read(data / 'observations.json', {}).get('newsSeen', {})}; state = merge_seen(read(data / 'chapter-images.json', {'items': {}}), seen['newsSeen'], now)
    save(box / 'chapter-images.json', state); save(box / 'observations.json', seen); save(box / 'links.json', {u: links(data, u) for u, x in state['items'].items() if due(x, now)})
def bring(data, box):
    """Recoge de la caja solo imágenes WebP cuya huella cuadra y un estado con la forma exacta; lo demás se tira."""
    f = box / 'chapter-images.json'
    if f.is_symlink() or not f.is_file() or f.stat().st_size > 5_000_000: raise ValueError('state')
    new, old = read(f, {}), read(data / 'chapter-images.json', {'items': {}}); num = lambda v: v if isinstance(v, int) and 0 <= v < 1 << 40 else 0; H = re.compile(r'[a-f0-9]{64}'); items = {}; own = {}
    def take(rel, sha, limit, before):
        if sha == before: return True
        b = webp(box / rel, limit)
        if b is None or hashlib.sha256(b).hexdigest() != sha: return False
        (data / rel).parent.mkdir(parents=True, exist_ok=True); (data / rel).write_bytes(b); return True
    for url, x in list(new['items'].items())[:20000]:
        m = EP.match(url)
        if not m or not isinstance(x, dict): continue
        y = {k: num(x[k]) for k in ('seen', 'tries', 'last') if k in x}; y.setdefault('seen', 0); sha = str(x.get('sha', ''))
        if x.get('source') in SOURCES and H.fullmatch(sha) and take(f'chapter-images/{m[1]}/{m[2]}.webp', sha, 200_000, old['items'].get(url, {}).get('sha')): y.update(source=x['source'], sha=sha)
        items[url] = y
    for key, v in list((new.get('own') or {}).items())[:5000]:
        if not EP.match(f'https://jkanime.net/{key}/') or not isinstance(v, list) or len(v) != 2 or not all(isinstance(h, str) and re.fullmatch(r'(?:[a-f0-9]{64})?', h) for h in v): continue
        if not v[1] or take(f'chapter-images-own/{key}.webp', v[1], 300_000, (old.get('own') or {}).get(key, ['', ''])[1]): own[key] = v
    for key in (old.get('own') or {}):
        if not own.get(key, ['', ''])[1]: (data / 'chapter-images-own' / (key + '.webp')).unlink(missing_ok=True)
    save(data / 'chapter-images.json', {'items': items, 'own': own, 'dirty': new.get('dirty') is True, 'published': num(new.get('published')), 'ownTry': num(new.get('ownTry'))})

def site(data, state, out):
    """Archivos públicos: n/<serie>-<capítulo>-<huella8>.webp y nuevos.json {schema:1,series:{serie:{capítulo:huella8}}}."""
    (out / 'assets/n').mkdir(parents=True); series = {}
    for url, x in state['items'].items():
        m = EP.match(url); f = data / 'chapter-images' / m[1] / f'{m[2]}.webp'
        if not x.get('source') or not f.exists(): continue
        b = webp(f, 200_000)
        if b is None or hashlib.sha256(b).hexdigest() != x['sha']: continue
        (out / 'assets/n' / f"{m[1]}-{m[2]}-{x['sha'][:8]}.webp").write_bytes(b); series.setdefault(m[1], {})[m[2]] = x['sha'][:8]
    mine = {}
    for key, (_, sha) in state.get('own', {}).items():
        s, n = key.split('/')
        if sha:
            f = data / 'chapter-images-own' / (key + '.webp'); b = webp(f, 300_000)
            if b is None or hashlib.sha256(b).hexdigest() != sha: continue
            (out / 'assets/n' / f'{s}-{n}-{sha[:8]}.webp').write_bytes(b)
        mine.setdefault(s, {})[n] = sha[:8]
    (out / 'assets/nuevos.json').write_text(json.dumps({'schema': 1, 'series': series, 'propias': mine}, separators=(',', ':')))
    (out / 'assets/_headers').write_text('/n/*\n  Cache-Control: public, max-age=31536000, immutable\n  X-Content-Type-Options: nosniff\n  Cross-Origin-Resource-Policy: same-site\n/nuevos.json\n  Cache-Control: public, max-age=300\n  Access-Control-Allow-Origin: *\n  X-Content-Type-Options: nosniff\n')
    (out / 'wrangler.json').write_text(json.dumps({'name': WORKER, 'account_id': ACCOUNT, 'compatibility_date': '2026-10-26', 'workers_dev': False, 'routes': [{'pattern': HOST, 'custom_domain': True}], 'assets': {'directory': './assets'}}))
    return sum(map(len, series.values()))

def main():
    data = pathlib.Path(os.environ['ZZ_DATA']); now = int(time.time())
    if '--pending' in sys.argv:
        state = merge_seen(read(data / 'chapter-images.json', {'items': {}}), read(data / 'observations.json', {}).get('newsSeen', {}), now)
        ready = now - state.get('ownTry', 0) >= EVERY and own_changed(state, own_list()) or any(due(x, now) for x in state['items'].values()) or state.get('dirty') and now - state.get('published', 0) >= EVERY
        return 0 if ready else 3
    if '--export' in sys.argv: export(data, pathlib.Path(sys.argv[-1]), now); return 0
    if '--import' in sys.argv: bring(data, pathlib.Path(sys.argv[-1])); return 0
    if '--publish' not in sys.argv:
        state, changed = work(data, now, wanted=own_list())
        print(json.dumps({'chapterImages': sum(1 for x in state['items'].values() if x.get('source')), 'new': changed, 'without': sum(1 for x in state['items'].values() if not x.get('source'))})); return 0
    state = read(data / 'chapter-images.json', {'items': {}})
    if not state.get('dirty') or now - state.get('published', 0) < EVERY: return 0
    with tempfile.TemporaryDirectory() as t:
        out = pathlib.Path(t) / 'site'; total = site(data, state, out)
        if not 0 < total < 15000: raise ValueError('Chapter image count outside limits')
        r = subprocess.run(['node', str(HERE / 'node_modules/wrangler/bin/wrangler.js'), 'deploy', '--config', str(out / 'wrangler.json')], env=dict(os.environ, WRANGLER_SEND_METRICS='false'), capture_output=True, timeout=120)
    if r.returncode: print('chapter images: publication failed, will retry'); return 1
    state['dirty'] = False; state['published'] = now; save(data / 'chapter-images.json', state); print(json.dumps({'chapterImagesPublished': total})); return 0
if __name__ == '__main__':
    try: code = main()
    except Exception as e: print('chapter images:', type(e).__name__); code = 1  # el registro es público: nunca direcciones
    raise SystemExit(code)
