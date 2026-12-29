"""30/12/2026 (Robin «Sí, las cinco»): la portada del Inicio se renueva sola, una vez al día.

Elige seis series para los huecos del carrusel que Robin deja libres (lo que él fija manda) y las deja en el editor, que las
mezcla al servir los ajustes: web, móvil y tele las reciben sin versión nueva. De dónde salen, por este orden:
como mucho dos de lo que más termina la gente (el editor solo dice las direcciones, nunca cuántos), los capítulos de los
últimos días (el mismo feed que ya tienen las apps) y, si faltan, series en emisión. Todas del catálogo, con su imagen ancha
publicada y sin las subidas de tono. Las de los días anteriores esperan su turno. Si algo falla se queda la lista anterior.
Aquí no se escribe ningún título: el registro es público.
"""
import datetime, hashlib, json, os, pathlib, sys, urllib.request
from discord_feed import newest_index, current_feed, read_state, EDITOR, EPISODE, _NoRedirect

HERE = pathlib.Path(__file__).resolve().parent
SLOTS, WATCHED, REST, SPARE = 6, 2, 3, 24   # huecos, máximo de «lo más visto», días de descanso y candidatas que se miran
AGENT = 'ZZAnime-nube (portada)'
mark = lambda text: hashlib.sha256(text.encode()).hexdigest()


def editor(key, body=None):
    request = urllib.request.Request(EDITOR + '/api/cloud/portada', data=None if body is None else json.dumps(body).encode(),
                                     headers={'User-Agent': AGENT, 'Content-Type': 'application/json'})
    request.add_unredirected_header('X-ZZ-Cloud', key)
    with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
        return json.loads(response.read(64 * 1024))


def wide(url):
    """La imagen ancha existe de verdad (sin ella la portada saldría con la carátula estirada)."""
    name = 'ed-' + url.split('/')[-2] if '/title/' in url else url.split('/')[-2]
    request = urllib.request.Request('https://fondos.zzanime.uk/f/' + name + '.webp?2', method='HEAD', headers={'User-Agent': AGENT})
    try:
        with urllib.request.build_opener(_NoRedirect()).open(request, timeout=15) as response:
            return response.status == 200 and response.headers.get('Content-Type', '').startswith('image/')
    except OSError:
        return False


def news():
    """Las series nuevas que la web y las apps ya conocen sin versión nueva."""
    try:
        with urllib.request.urlopen(urllib.request.Request('https://zzanime.uk/api/listas', headers={'User-Agent': AGENT}), timeout=15) as response:
            return ['https://jkanime.net/' + r['slug'] + '/' for r in json.loads(response.read(512 * 1024)).get('news', [])]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def series_of(feed):
    """Series del feed, primero la del capítulo más reciente, sin repetir."""
    return list(dict.fromkeys('https://jkanime.net/' + EPISODE.match(r['url']).group(1) + '/' for r in feed))


def choose(day, feed, airing, told, known, racy, past, has_wide):
    """Las de hoy. past: {día: [series]} de los últimos días."""
    closed = set(told.get('pinned') or []) | set(told.get('hidden') or [])
    recent = {u for d, urls in past.items() if d < day for u in urls}
    good = lambda u: u not in closed and mark(u)[:16] not in racy and ('/title/' in u or u in known)
    turn = lambda urls: sorted(urls, key=lambda u: mark(day + u))
    watched = [u for u in told.get('watched') or [] if good(u)]
    fresh = [u for u in feed if good(u)]
    order = [u for u in watched if u not in recent][:WATCHED]
    order += [u for u in fresh if u not in recent] + [u for u in turn(airing) if good(u) and u not in recent]
    order += turn([u for u in fresh + watched if u in recent])   # si no hay más, vuelven las de estos días
    picks = []
    for u in list(dict.fromkeys(order))[:SPARE]:
        if len(picks) == SLOTS:
            break
        if has_wide(u):
            picks.append(u)
    return picks


def main(data=None, now=None, ask=editor, has_wide=wide, new=news):
    data = pathlib.Path(data or os.environ.get('ZZ_DATA', ''))
    key = os.environ.get('ZZ_EDITOR_CLOUD_KEY', '').strip()
    day = (now or datetime.datetime.now(datetime.timezone.utc)).date().isoformat()
    path = data / 'home-picks.json'
    past = read_state(path, {})
    if not key or day in past:
        return 0
    try:
        told = ask(key)
        known = {r['url'] for r in json.loads((HERE / 'catalogue.json').read_text(encoding='utf-8'))} | set(new())
        racy = set(json.loads((HERE / 'portada-no.json').read_text(encoding='utf-8')))
        airing = [r[0] for r in json.loads((HERE.parent / 'premieres' / 'airing.json').read_text(encoding='utf-8'))['items']]
        picks = choose(day, series_of(current_feed(newest_index(data))), airing, told, known, racy, past, has_wide)
        if len(picks) < 3:
            print(json.dumps({'portada': 'pocas', 'series': len(picks)}))
            return 0
        ask(key, {'day': day, 'items': picks})
    except Exception as error:  # red, editor o archivo: la portada sigue como estaba y se reintenta en la siguiente vuelta
        print(json.dumps({'portada': 'reintento', 'error': type(error).__name__}))
        return 0
    past[day] = picks
    path.write_text(json.dumps({d: past[d] for d in sorted(past)[-REST:]}, separators=(',', ':')), encoding='utf-8')
    print(json.dumps({'portada': 'puesta', 'series': len(picks)}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
