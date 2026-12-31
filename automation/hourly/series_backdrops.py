"""21/12/2026 (Robin): cada serie nueva consigue sola su fondo ancho para la ficha, en la nube y sin PC.

AniList (id del mapa o título exacto, una sola coincidencia) → ani.zip → «Fanart» de TheTVDB (≥1280 de ancho, apaisada) → WebP 1280.
22/12 (Robin, Fool Night): si no hay Fanart, la imagen panorámica de la propia ficha de AniList (≥1200×380), sin agrandarla.
Series subidas de tono (adulta, Ecchi/Hentai o mucho desnudo): sin fondo, se queda la portada. Sin fondo aún: se reintenta cada
semana 8 veces y luego cada mes. Los 3.761 fondos del PC y los 125 retirados van en backdrops-done.json y no se tocan.
31/12 (Robin): también las fichas nuevas del editor (ed-<id>); qué ficha y dónde mirar lo decide antes ficha_backdrops.py.
Estado: series-backdrops.json y series-backdrops/<serie>.webp. Se publica en el Worker zzanime-fondos-nuevos (sin dirección
propia): fondos.zzanime.uk lo consulta cuando no tiene el fondo. Si algo falla, la vuelta de capítulos no se entera.
  series_backdrops.py --pending   código 0 si hay algo que hacer
  series_backdrops.py --export|--import <caja>   pasa lo justo a la caja aislada y recoge solo WebP con huella
  series_backdrops.py             busca y guarda (abre páginas e imágenes de fuera: sin ningún secreto en su entorno)
  series_backdrops.py --publish   solo publica lo guardado (CLOUDFLARE_API_TOKEN)
"""
import hashlib, http.client, io, json, os, pathlib, re, subprocess, sys, tempfile, time, unicodedata, urllib.parse, urllib.request
HERE = pathlib.Path(__file__).resolve().parent
SLUG = re.compile(r'^https://jkanime\.net/([a-z0-9-]{1,160})/$')
FANART = re.compile(r'^https://artworks\.thetvdb\.com/[A-Za-z0-9/._-]{1,300}\.(?:jpe?g|png|webp)$')
BANNER = re.compile(r'^https://s[1-4]\.anilist\.co/file/anilistcdn/media/anime/banner/[A-Za-z0-9._-]{1,120}\.(?:jpe?g|png|webp)$')
FANTV = re.compile(r'^https://assets\.fanart\.tv/fanart/[A-Za-z0-9/._%-]{1,300}\.(?:jpe?g|png)$')
OWN = re.compile(r'^https://(?:editor\.zzanime\.uk|zzanime-editor\.zzcoredev\.workers\.dev)/api/wide/[0-9a-f-]{36}/[0-9a-f]{64}$')
COPY = re.compile(r'^https://fondos\.zzanime\.uk/f/[a-z0-9-]{1,160}\.webp$')
WORKER, ACCOUNT = 'zzanime-fondos-nuevos', '3407d07c06229321d34863cf0fdac02d'
PER_RUN, EVERY, WEEK, MONTH = 6, 30 * 60, 7 * 86400, 30 * 86400
NET = (OSError, ValueError, http.client.HTTPException)
class Safe(urllib.request.HTTPRedirectHandler):
    """Un servidor de fuera no puede mandarnos a otra cosa que una web https normal."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not re.match(r'^https://(?:[a-z0-9-]+\.)+[a-z]{2,15}/', newurl, re.I): raise ValueError('redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)
OPEN = urllib.request.build_opener(Safe).open

def read(path, default):
    try: return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError): return default
def save(path, value):
    t = path.with_suffix('.tmp'); t.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True), encoding='utf-8'); t.replace(path)
def fetch(url, data=None, limit=8_000_000):
    if not (url == 'https://graphql.anilist.co' and data or url.startswith('https://api.ani.zip/mappings?anilist_id=') or any(k.match(url) for k in (FANART, BANNER, FANTV, OWN, COPY))): return None
    h = {'User-Agent': 'ZZAnime-Data/1', 'Accept': 'application/json' if data or 'ani.zip' in url else 'image/*', 'Content-Type': 'application/json'}
    try:
        time.sleep(.7)
        with OPEN(urllib.request.Request(url, data=data, headers=h), timeout=20) as r: b = r.read(limit + 1)
        return b if len(b) <= limit else None
    except NET: return None
mark = lambda text: hashlib.sha256(text.encode()).hexdigest()[:16]
def norm(t): return re.sub(r'[^a-z0-9]+', '', unicodedata.normalize('NFKD', str(t or '')).encode('ascii', 'ignore').decode().casefold())

def series(data):
    """Series del catálogo y las nuevas aceptadas: {serie: (título, año)}; las nuevas primero."""
    out = {}
    for r in list(read(data / 'new-series.json', {}).get('accepted', {}).items()) + [(x.get('url'), x) for x in read(HERE / 'catalogue.json', [])]:
        u, x = r; m = SLUG.match(u or '')
        if m and isinstance(x, dict) and m[1] not in out: out[m[1]] = (str(x.get('title') or '')[:200], x.get('year') if isinstance(x.get('year'), int) else None)
    return out
def due(x, now):
    if not x: return True
    if x.get('state') in ('ok', 'delicada', 'ya'): return False
    return now - x.get('last', 0) >= (WEEK if x.get('tries', 0) < 8 else MONTH)
def pick(data, state, now):
    done = set(read(HERE / 'backdrops-done.json', [])); items = state.get('items', {})
    return [(s, t, y) for s, (t, y) in series(data).items() if s not in done and due(items.get(s), now)][:PER_RUN]

FIELDS = 'id format isAdult genres tags{name rank} title{romaji english native} synonyms startDate{year}'
def anilist(slug, title, year, ids, get=fetch, kind=None):
    """(id, delicada) o (None, None). Por título solo vale una única serie con ese título exacto (y el año, si lo sabemos)."""
    def ask(q, v):
        try: return json.loads(get('https://graphql.anilist.co', json.dumps({'query': q, 'variables': v}).encode()) or b'{}')['data']
        except (ValueError, KeyError, TypeError): return None
    if ids.get(slug): d = ask('query($i:Int){Media(id:$i,type:ANIME){%s}}' % FIELDS, {'i': ids[slug]}); found = [d['Media']] if d and d.get('Media') else []
    else:
        d = ask('query($s:String){Page(perPage:10){media(search:$s,type:ANIME){%s}}}' % FIELDS, {'s': title}) if norm(title) else None
        found = [m for m in ((d or {}).get('Page') or {}).get('media') or [] if norm(title) in {norm(m['title'].get(k)) for k in ('romaji', 'english', 'native')} | {norm(s) for s in m.get('synonyms') or []}
                 and (year is None or (m.get('startDate') or {}).get('year') in (None, year))]
    if kind: found = [m for m in found if m.get('format') != ('TV' if kind == 'movie' else 'MOVIE')]
    if len(found) != 1: return None, None
    m = found[0]; tags = {t['name']: t.get('rank') or 0 for t in m.get('tags') or []}
    return m['id'], bool(m.get('isAdult') or {'Ecchi', 'Hentai'} & set(m.get('genres') or []) or tags.get('Nudity', 0) >= 40)
def wide(b, width=1600, shape=(1.4, 5.2), least=1200):
    """WebP de una imagen apaisada, grande y que no sea un color liso, sin agrandarla; o None."""
    from PIL import Image, ImageStat
    Image.MAX_IMAGE_PIXELS = 40_000_000
    try:
        im = Image.open(io.BytesIO(b or b'')); im.load(); w, h = im.size
        if w < least or not shape[0] < w / h < shape[1] or ImageStat.Stat(im.convert('L').resize((160, 90))).stddev[0] < 10: return None
        k = min(1, width / w); im = im.convert('RGB').resize((round(w * k), round(h * k)), Image.LANCZOS)
        for q in (82, 74, 64):
            o = io.BytesIO(); im.save(o, 'WEBP', quality=q, method=5)
            if len(o.getvalue()) <= 380_000: return o.getvalue()
    except Exception: pass
    return None
def ficha(key, title, year, x, get=fetch):
    """(estado, imagen) de una ficha del editor. La que subió Robin manda; una serie subida de tono se queda sin ella."""
    for u in (x.get('own'), x.get('copy')):
        b = wide(get(u), least=1000) if u else None
        if b: return 'ok', b
    i = bad = None
    for t in [None] if x.get('al') else [title] + list(x.get('names') or []):
        i, bad = anilist(key, t or title, year, {key: x['al']} if x.get('al') else {}, get, x.get('kind'))
        if i: break
    if i and bad: return 'delicada', None
    b = i and backdrop(i, get, 1600)
    for u in [] if b else x.get('fan') or []:
        b = wide(get(u), shape=(1.6, 1.9), least=1280)
        if b: break
    b = b or i and banner(i, get)
    return ('ok', b) if b else ('sin-fondo' if i or x.get('fan') else 'sin-id', None)
def backdrop(anilist_id, get=fetch, width=1280):
    """WebP 1280 de ancho del Fanart (1600 en las fichas), o None."""
    try: img = [i['url'] for i in json.loads(get(f'https://api.ani.zip/mappings?anilist_id={int(anilist_id)}') or b'{}').get('images') or [] if i.get('coverType') == 'Fanart' and FANART.match(i.get('url') or '')]
    except (ValueError, AttributeError, TypeError): return None
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = 40_000_000
    block = set(read(HERE / 'backdrops-blocked.json', []))  # las que Robin no quiere (retiradas a ojo el 21/12)
    for u in [u for u in img if u not in block][:2]:
        b = get(u)
        if not b: continue
        if width != 1280:
            r = wide(b, width, (1.6, 1.9), 1280)
            if r: return r
            continue
        try:
            im = Image.open(io.BytesIO(b)); im.load(); w, h = im.size
            if w < 1280 or not 1.6 < w / h < 1.9: continue
            o = io.BytesIO(); im.convert('RGB').resize((1280, round(1280 * h / w)), Image.LANCZOS).save(o, 'WEBP', quality=80, method=5); return o.getvalue()
        except Exception: continue
    return None
def banner(anilist_id, get=fetch):
    """WebP de la panorámica de AniList (como mucho 1900×720), o None."""
    try: u = json.loads(get('https://graphql.anilist.co', json.dumps({'query': 'query($i:Int){Media(id:$i,type:ANIME){bannerImage}}', 'variables': {'i': int(anilist_id)}}).encode()) or b'{}')['data']['Media']['bannerImage']
    except (ValueError, KeyError, TypeError): return None
    if not BANNER.match(u or '') or u in set(read(HERE / 'backdrops-blocked.json', [])): return None
    from PIL import Image, ImageStat
    Image.MAX_IMAGE_PIXELS = 40_000_000
    try:
        im = Image.open(io.BytesIO(get(u) or b'')); im.load(); w, h = im.size
        if w < 1200 or h < 380 or not 1.6 < w / h < 5.2: return None
        c = min(w, round(h * 16 / 9))  # lo que se verá en la tarjeta: si es un color liso, no vale
        if ImageStat.Stat(im.convert('L').crop(((w - c) // 2, 0, (w + c) // 2, h)).resize((160, 90))).stddev[0] < 14: return None
        k = min(1, 1900 / w, 720 / h); o = io.BytesIO(); im.convert('RGB').resize((round(w * k), round(h * k)), Image.LANCZOS).save(o, 'WEBP', quality=80, method=5); return o.getvalue()
    except Exception: return None
def work(data, now, get=fetch):
    state = read(data / 'series-backdrops.json', {'items': {}}); ids = read(HERE / 'chapter-anilist.json', {}); new = 0
    for s, t, y, *more in read(data / 'candidates.json', []):
        if more:
            x = dict(state['items'].get(s) or {}); had = x.get('state') == 'ok'; x.update(tries=x.get('tries', 0) + 1, last=now); st, b = ficha(s, t, y, more[0], get)
            if b:
                (data / 'series-backdrops').mkdir(exist_ok=True); (data / 'series-backdrops' / f'{s}.webp').write_bytes(b)
                x.update(state='ok', sha=hashlib.sha256(b).hexdigest(), src=mark(more[0].get('own') or '')); state['dirty'] = True; new += 1
            elif not had: x['state'] = st  # si ya tenía una, no se pierde
            state['items'][s] = x; continue
        x = dict(state['items'].get(s) or {}); x.update(tries=x.get('tries', 0) + 1, last=now)
        i, bad = anilist(s, t, y, ids, get)
        if i and bad: x['state'] = 'delicada'
        elif i:
            b = backdrop(i, get) or banner(i, get)
            if b:
                (data / 'series-backdrops').mkdir(exist_ok=True); (data / 'series-backdrops' / f'{s}.webp').write_bytes(b)
                x.update(state='ok', sha=hashlib.sha256(b).hexdigest()); state['dirty'] = True; new += 1
            else: x['state'] = 'sin-fondo'
        else: x['state'] = 'sin-id'
        state['items'][s] = x
    save(data / 'series-backdrops.json', state); return state, new

def webp(path, limit=400_000):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit: return None
    b = path.read_bytes(); return b if b[:4] == b'RIFF' and b[8:12] == b'WEBP' else None
def export(data, box, now):
    """A la caja aislada solo va el estado y las series que tocan."""
    state = read(data / 'series-backdrops.json', {'items': {}}); save(box / 'series-backdrops.json', state); save(box / 'candidates.json', pick(data, state, now) + read(data / 'ficha-candidates.json', [])[:8])
    (data / 'ficha-candidates.json').unlink(missing_ok=True)  # una sola vez: si la caja falla, se vuelve a mirar más tarde, no en cada vuelta
def bring(data, box):
    """De la caja solo vuelven WebP cuya huella cuadra y un estado con la forma exacta."""
    f = box / 'series-backdrops.json'
    if f.is_symlink() or not f.is_file() or f.stat().st_size > 3_000_000: raise ValueError('state')
    new, old = read(f, {}), read(data / 'series-backdrops.json', {'items': {}}); num = lambda v: v if isinstance(v, int) and 0 <= v < 1 << 40 else 0; items = {}
    for s, x in list((new.get('items') or {}).items())[:20000]:
        if not SLUG.match(f'https://jkanime.net/{s}/') or not isinstance(x, dict): continue
        y = {'tries': num(x.get('tries')), 'last': num(x.get('last')), 'state': x.get('state') if x.get('state') in ('delicada', 'sin-fondo', 'sin-id', 'ya') else 'sin-fondo'}
        sha = str(x.get('sha', '')); before = (old['items'].get(s) or {}).get('sha')
        if x.get('state') == 'ok' and re.fullmatch(r'[a-f0-9]{64}', sha):
            b = webp(box / 'series-backdrops' / f'{s}.webp') if sha != before else True
            if b is True or b and hashlib.sha256(b).hexdigest() == sha:
                if b is not True: (data / 'series-backdrops').mkdir(exist_ok=True); (data / 'series-backdrops' / f'{s}.webp').write_bytes(b)
                y.update(state='ok', sha=sha)
                if re.fullmatch(r'[a-f0-9]{16}', str(x.get('src', ''))): y['src'] = x['src']
        items[s] = y
    save(data / 'series-backdrops.json', {'items': items, 'dirty': new.get('dirty') is True or old.get('dirty') is True, 'published': num(old.get('published')), 'fichas': num(old.get('fichas')), 'fichasAll': num(old.get('fichasAll'))})
def site(data, state, out):
    (out / 'assets/f').mkdir(parents=True); n = 0
    for s, x in state['items'].items():
        b = webp(data / 'series-backdrops' / f'{s}.webp') if x.get('state') == 'ok' else None
        if b and hashlib.sha256(b).hexdigest() == x.get('sha'): (out / 'assets/f' / f'{s}.webp').write_bytes(b); n += 1
    (out / 'assets/_headers').write_text('/f/*\n  Cache-Control: public, max-age=86400\n  X-Content-Type-Options: nosniff\n  Cross-Origin-Resource-Policy: same-site\n')
    (out / 'wrangler.json').write_text(json.dumps({'name': WORKER, 'account_id': ACCOUNT, 'compatibility_date': '2026-10-26', 'workers_dev': False, 'assets': {'directory': './assets'}}))
    return n
def main():
    data = pathlib.Path(os.environ['ZZ_DATA']); now = int(time.time())
    if '--pending' in sys.argv:
        state = read(data / 'series-backdrops.json', {'items': {}})
        return 0 if pick(data, state, now) or read(data / 'ficha-candidates.json', []) or state.get('dirty') and now - state.get('published', 0) >= EVERY else 3
    if '--export' in sys.argv: export(data, pathlib.Path(sys.argv[-1]), now); return 0
    if '--import' in sys.argv: bring(data, pathlib.Path(sys.argv[-1])); return 0
    if '--publish' not in sys.argv:
        state, new = work(data, now); print(json.dumps({'seriesBackdrops': sum(1 for x in state['items'].values() if x.get('state') == 'ok'), 'new': new})); return 0
    state = read(data / 'series-backdrops.json', {'items': {}})
    if not state.get('dirty') or now - state.get('published', 0) < EVERY: return 0
    with tempfile.TemporaryDirectory() as t:
        out = pathlib.Path(t) / 'site'; total = site(data, state, out)
        if not 0 < total < 5000: return 0
        r = subprocess.run(['node', str(HERE / 'node_modules/wrangler/bin/wrangler.js'), 'deploy', '--config', str(out / 'wrangler.json')], env=dict(os.environ, WRANGLER_SEND_METRICS='false'), capture_output=True, timeout=100)
    if r.returncode: print('series backdrops: publication failed, will retry'); return 1
    state['dirty'] = False; state['published'] = now; save(data / 'series-backdrops.json', state); print(json.dumps({'seriesBackdropsPublished': total})); return 0
if __name__ == '__main__':
    try: code = main()
    except Exception as e: print('series backdrops:', type(e).__name__); code = 1  # el registro es público: nunca direcciones
    raise SystemExit(code)
