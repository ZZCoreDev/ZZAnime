"""31/12/2026 (Robin: «Si preparalo»): cada ficha nueva del editor consigue sola su imagen ancha, en la nube y sin PC.

Aquí solo se decide qué fichas la necesitan y dónde puede estar; las imágenes las baja la caja aislada de series_backdrops.py,
que también las publica (f/ed-<id>.webp). Orden: la ancha que Robin subió a la ficha → la de su serie si es un «Episodio 0» →
AniList y TheTVDB → fanart.tv. La película o serie se reconoce con las reglas de automation/fichas (Wikidata); lo dudoso se queda
sin imagen y se reintenta como las series: cada semana 8 veces y luego cada mes.
El registro es público: solo salen cantidades, nunca un título ni una dirección.
"""
import concurrent.futures, json, os, pathlib, re, sys, time, urllib.error, urllib.request
import series_backdrops as B
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'fichas'))
import fichas as F  # reglas para reconocer una ficha en Wikidata

EDITOR = 'https://zzanime-editor.zzcoredev.workers.dev'
UUID = re.compile(r'^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$')
PER_RUN, LOOK, FULL, HEADS = 4, 30 * 60, 6 * 3600, 400
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None  # la llave nunca sigue a otra parte
OPEN = urllib.request.build_opener(NoRedirect()).open

def catalogue(key):
    r = urllib.request.Request(EDITOR + '/api/catalogue-all', headers={'User-Agent': 'ZZAnime-nube (fichas)', 'Accept': 'application/json', 'X-ZZ-Editor': '1'})
    r.add_unredirected_header('X-ZZ-Cloud', key)
    with OPEN(r, timeout=40) as x: return json.loads(x.read(32 * 1024 * 1024)).get('items')
def has_wide(name):
    """True, False, o None si no se sabe (entonces no se toca)."""
    try:
        with OPEN(urllib.request.Request(f'https://fondos.zzanime.uk/f/{name}.webp', method='HEAD', headers={'User-Agent': 'ZZAnime-nube (fichas)'}), timeout=15) as x: return x.status == 200
    except urllib.error.HTTPError as e: return False if e.code == 404 else None
    except OSError: return None
def fanart(kind, number, key):
    """Escenas anchas de fanart.tv: primero las que no llevan letras y las que más gustan."""
    r = urllib.request.Request(f'https://webservice.fanart.tv/v3/{kind}/{number}', headers={'User-Agent': 'backdrop-finder/1.0', 'Accept': 'application/json'})
    r.add_unredirected_header('api-key', key)
    try:
        with OPEN(r, timeout=25) as x: d = json.loads(x.read(3_000_000))
    except (OSError, ValueError): return []
    rows = [x for x in d.get('showbackground' if kind == 'tv' else 'moviebackground') or [] if isinstance(x, dict)]
    likes = lambda x: int(x['likes']) if str(x.get('likes', '')).isdigit() else 0
    rows.sort(key=lambda x: (x.get('lang') not in ('', '00', None), -likes(x)))
    return [u for u in (str(x.get('url', '')).replace('http://', 'https://') for x in rows) if B.FANTV.match(u)][:3]

def row(item):
    """Lo que hace falta de una ficha, o None."""
    b = item.get('body') if isinstance(item, dict) else None
    if not isinstance(b, dict) or not UUID.match(str(item.get('id'))) or b.get('kind') not in ('series', 'movie'): return None
    title = str(b.get('title') or '').strip()
    if not title or len(title) > 200 or any(ord(c) < 32 for c in title): return None
    names = [a.strip() for a in b.get('aliases') or [] if isinstance(a, str) and 1 < len(a) <= 200]
    zero = next((a[11:].lower() for a in names if a.startswith('capitulo-0:')), '')
    own = str(b.get('bannerUrl') or '')
    return {'id': item['id'], 'key': 'ed-' + item['id'], 'title': title, 'kind': b['kind'], 'year': b.get('year') if isinstance(b.get('year'), int) else 0,
            'names': [a for a in names if not a.startswith('capitulo-0:')][:4], 'own': own if B.OWN.match(own) else '',
            'copy': f'https://fondos.zzanime.uk/f/{zero}.webp' if B.SLUG.match(f'https://jkanime.net/{zero}/') else ''}
def due(x, r, now):
    """También si Robin sube una ancha propia después de que la nube encontrara otra."""
    if x and x.get('state') == 'ok' and r['own'] and x.get('src') != B.mark(r['own']): return now - x.get('last', 0) >= B.EVERY
    return B.due(x, now)
def recognise(rows, look=F.look, entities=F.entities, wait=time.sleep):
    """id -> {'al','imdb','tmdb','tvdb'} de las que se reconocen sin dudas."""
    sure = {i: s['q'] for i, (s, _) in look(rows).items() if s}
    if not sure: return {}
    e = entities(set(sure.values()), 'claims', F.ask, wait); out = {}
    for i, q in sure.items():
        def one(p, shape):
            v = list(dict.fromkeys(str(x) for x in F.values(e.get(q) or {}, p) if isinstance(x, str) and re.fullmatch(shape, x)))
            return v[0] if len(v) == 1 else ''  # dos números para lo mismo: mejor ninguno
        out[i] = {'al': one('P8729', r'\d{1,7}'), 'imdb': one('P345', r'tt\d{6,9}'), 'tmdb': one('P4947', r'\d{1,8}'), 'tvdb': one('P4835', r'\d{1,8}')}
    return out
def candidate(r, known, key, scenes=fanart):
    k = known.get(r['id']) or {}; fan = []
    if key and not r['own']:
        if r['kind'] == 'movie' and (k.get('tmdb') or k.get('imdb')): fan = scenes('movies', k.get('tmdb') or k['imdb'], key)
        elif r['kind'] == 'series' and k.get('tvdb'): fan = scenes('tv', k['tvdb'], key)
    return [r['key'], r['title'], r['year'] or None, {'kind': r['kind'], 'names': r['names'], 'own': r['own'], 'copy': r['copy'], 'al': int(k['al']) if k.get('al') else 0, 'fan': fan}]

def main(data, now, key, fan='', get=catalogue, wide=has_wide, known=recognise, scenes=fanart):
    path = data / 'series-backdrops.json'; state = B.read(path, {'items': {}}); items = state.setdefault('items', {}); at = state.get('fichas', 0)
    if not key or now - at < LOOK: return 'no toca'
    seen = B.read(data / 'discord-fichas.json', {}).get('known') or []  # la lista de «Nueva serie»: si hay una que no conocemos, toca ya
    if now - state.get('fichasAll', 0) < FULL and not any('ed-' + str(i) not in items for i in seen) and not any(k.startswith('ed-') and B.due(x, now) for k, x in items.items()): return 'sin novedades'
    state['fichas'] = now; B.save(path, state)  # si algo falla, no se insiste hasta dentro de media hora
    every = get(key)
    if not isinstance(every, list) or len(every) < 100: return 'sin catálogo'
    rows = [r for r in map(row, every) if r]; state['fichasAll'] = now; live = {r['key'] for r in rows}
    for k in [k for k in items if k.startswith('ed-') and k not in live]:
        if items.pop(k).get('state') == 'ok': state['dirty'] = True
    new = [r for r in rows if r['key'] not in items][:HEADS]
    with concurrent.futures.ThreadPoolExecutor(8) as pool: has = dict(zip([r['key'] for r in new], pool.map(lambda r: wide(r['key']), new)))
    for k, yes in has.items():
        if yes: items[k] = {'state': 'ya', 'tries': 0, 'last': now}
    todo = [r for r in rows if (has.get(r['key']) is False if r['key'] not in items else due(items[r['key']], r, now))][:PER_RUN]
    if {r['key'] for r in rows} - set(items) - {r['key'] for r in todo}: state['fichasAll'] = 0  # quedan por mirar: en la siguiente
    B.save(path, state)
    if not todo: return f'{len(rows)} fichas, todas con imagen'
    ask = [{'id': r['id'], 'title': r['title'], 'kind': r['kind'], 'year': r['year']} for r in todo if not r['own'] and not r['copy']]
    try: ids = known(ask) if ask else {}
    except (F.Rest, OSError, ValueError, KeyError): ids = {}  # Wikidata descansa: se prueba solo con AniList
    B.save(data / 'ficha-candidates.json', [candidate(r, ids, fan, scenes) for r in todo])
    return f'{len(rows)} fichas, {len(todo)} por buscar, {len(ids)} reconocidas'
if __name__ == '__main__':
    try: print('fichas:', main(pathlib.Path(os.environ['ZZ_DATA']), int(time.time()), os.environ.get('ZZ_EDITOR_CLOUD_KEY', '').strip(), os.environ.get('ZZ_FANART_KEY', '').strip()))
    except Exception as e: sys.exit('fichas: ' + type(e).__name__)
