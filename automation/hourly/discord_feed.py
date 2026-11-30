"""30/11/2026 (Robin): anuncia en el canal #nuevos-capitulos de Discord los capítulos nuevos ya publicados.

Lee el índice que la app ya tiene (published-assets/indexes/*.bin, el feed de 7 días), compara con
discord-posted.json y manda solo los que faltan, con portada, enlace a la web y botón «Ver episodio».
Una vez al día (desde las 17:00 UTC) manda también «Anime del día» con una serie del catálogo, sin repetir en 120 días.
Portadas y sinopsis salen de series-meta.json (copia del buscador del editor; las portadas son públicas en
portadas.zzanime.uk). El webhook es un secreto cifrado de GitHub (ZZ_DISCORD_WEBHOOK): nunca se imprime.
Si falta o Discord falla, no rompe la vuelta: se reintenta en la siguiente.
30/11/2026 (Robin, «Chicho Terremoto»): cada 30 min mira también la lista de fichas del editor (con la llave de la
nube ZZ_EDITOR_CLOUD_KEY, la misma de «Enlaces de tus fichas») y anuncia «Nueva serie» / «Nueva película» una sola
vez por ficha (discord-fichas.json). La primera vez da por conocidas todas las fichas que ya había y solo anuncia la
última publicada en las 24 h anteriores (prueba). Una ficha sin capítulos espera a tenerlos; si aparecen más de 20
de golpe (una importación) no se anuncian, para no inundar el canal.
30/11/2026 (Robin): también los capítulos nuevos de esas fichas, un mensaje por ficha («Capítulo 5» / «Capítulos 5–8»),
con el enlace al capítulo; la primera vez lo que ya había se da por anunciado.
"""
import datetime, hashlib, json, os, re, sys, time, urllib.request, urllib.error, pathlib

EPISODE = re.compile(r'^https://jkanime\.net/([a-z0-9][a-z0-9_.-]{0,150})/([1-9][0-9]{0,4})/$')
SERIES = re.compile(r'^https://jkanime\.net/([a-z0-9][a-z0-9_.-]{0,150})/$')
HOOK = re.compile(r'^https://(?:canary\.|ptb\.)?discord(?:app)?\.com/api/webhooks/[0-9]{5,30}/[A-Za-z0-9_-]{20,200}$')
POSTER = re.compile(r'^[a-f0-9]{64}\.(?:jpg|png|webp)$')
FIRST_RUN = 3          # la primera vez solo los 3 más recientes; el resto se da por anunciado
PER_RUN = 10           # como mucho 10 por vuelta
KEEP_DAYS = 10
DAILY_HOUR = 17        # «Anime del día» a partir de las 17:00 UTC (18:00 en España en invierno)
DAILY_NO_REPEAT = 120  # días sin repetir serie en «Anime del día»
COLOR = 0xF5A623
ICON = 'https://zzanime.uk/icono-zz.png'
WEB = 'https://zzanime.uk/s/serie/'
EDITOR = 'https://zzanime-editor.zzcoredev.workers.dev'  # igual que manual_links.py (probado con la llave de la nube)
FICHA_WEB = 'https://zzanime.uk/s/ficha/'
FICHA_IMG = 'https://editor.zzanime.uk/api/images/'   # portadas públicas del editor
UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
SHA = re.compile(r'^[a-f0-9]{64}$')
FICHAS_EVERY = 30 * 60    # la lista del editor se mira como mucho cada 30 min
FICHAS_FIRST_HOURS = 24   # primera vez: solo la última ficha publicada en estas horas
FICHAS_PER_RUN = 5
FICHAS_FLOOD = 20         # más nuevas que esto de golpe = importación: se dan por conocidas sin anunciar


def newest_index(data):
    """The newest published index (the one the apps are reading now)."""
    best = None
    for path in (data / 'published-assets' / 'indexes').glob('*.bin'):
        try:
            index = json.loads(path.read_bytes())
        except (ValueError, OSError):
            continue
        if isinstance(index, dict) and isinstance(index.get('feed'), dict) and (best is None or str(index.get('createdAt', '')) > str(best.get('createdAt', ''))):
            best = index
    return best or {}


def current_feed(index):
    rows = index.get('feed', {}).get('episodes', [])
    return [r for r in rows if isinstance(r, dict) and isinstance(r.get('url'), str) and EPISODE.match(r['url'])]


def load_meta(path):
    """url de serie -> [título, portada, año, tipo, sinopsis]. Acepta también el catalogue.json antiguo (url/title)."""
    try:
        rows = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
    except (ValueError, OSError):
        return {}
    out = {}
    if isinstance(rows, dict):
        for url, row in rows.items():
            if isinstance(url, str) and SERIES.match(url) and isinstance(row, list) and len(row) >= 5 and all(isinstance(x, str) for x in row[:5]):
                out[url] = [row[0].strip()[:200], row[1] if POSTER.match(row[1]) else '', row[2][:4], row[3][:20], row[4][:500]]
    elif isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict) and isinstance(row.get('url'), str) and isinstance(row.get('title'), str):
                out[row['url'].rstrip('/') + '/'] = [row['title'].strip()[:200], '', '', '', '']
    return out


def poster(meta_row):
    return 'https://portadas.zzanime.uk/posters/' + meta_row[1] if meta_row and meta_row[1] else ''


def iso(value):
    return value if isinstance(value, str) and re.match(r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z$', value) else None


def episode_message(row, meta):
    url = row['url']
    slug, number = EPISODE.match(url).groups()
    m = meta.get('https://jkanime.net/' + slug + '/')
    title = (m[0] if m and m[0] else slug.replace('-', ' ').title())
    link = WEB + slug + '/' + number
    embed = {'author': {'name': 'Nuevo episodio publicado'}, 'title': ('Capítulo ' + number + ' · ' + title)[:256], 'url': link,
             'description': 'Ya disponible en ZZAnime: web, app móvil y app de TV.', 'color': COLOR,
             'footer': {'text': 'ZZAnime', 'icon_url': ICON}}
    if poster(m):
        embed['image'] = {'url': poster(m)}
    if iso(row.get('firstSeenAt')):
        embed['timestamp'] = row['firstSeenAt']
    return {'embeds': [embed], 'button': ('Ver episodio', link)}


def daily_message(url, m, episodes):
    slug = SERIES.match(url).group(1)
    link = WEB + slug
    kind = m[3] or 'Anime'
    embed = {'author': {'name': 'Anime del día · ' + kind}, 'title': m[0][:256], 'url': link, 'color': COLOR,
             'description': m[4][:600], 'footer': {'text': 'ZZAnime', 'icon_url': ICON}, 'fields': []}
    if m[3]:
        embed['fields'].append({'name': '📖 Formato', 'value': m[3], 'inline': True})
    if m[2]:
        embed['fields'].append({'name': '📅 Año', 'value': m[2], 'inline': True})
    if episodes:
        embed['fields'].append({'name': '🎬 Capítulos', 'value': str(episodes), 'inline': True})
    if poster(m):
        embed['thumbnail'] = {'url': poster(m)}
    return {'embeds': [embed], 'button': ('Ver en ZZAnime', link)}


def episodes_of(index, url):
    row = index.get('series', {}).get(hashlib.sha256(url.encode()).hexdigest())
    n = row.get('episodes') if isinstance(row, dict) else None
    return n if isinstance(n, int) and 0 < n < 100000 else 0


def pick_daily(meta, index, recent, day):
    """Serie del día: con portada y sinopsis decente, que la app tenga (está en el índice) y sin repetir."""
    pool = sorted(u for u, m in meta.items() if m[1] and len(m[4]) >= 80 and u not in recent and episodes_of(index, u))
    if not pool:
        return None
    return pool[int(hashlib.sha256(day.encode()).hexdigest(), 16) % len(pool)]


def pending(feed, posted):
    """Feed is newest first. First run: only the newest FIRST_RUN; the rest is marked as already announced."""
    fresh = [r for r in feed if r['url'] not in posted]
    if not posted:
        return fresh[:FIRST_RUN], fresh[FIRST_RUN:]
    return fresh[:PER_RUN], []


def post(hook, body):
    request = urllib.request.Request(hook, data=json.dumps(body).encode(), method='POST',
                                     headers={'Content-Type': 'application/json', 'User-Agent': 'ZZAnime-nube (discord_feed)'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.status
        except urllib.error.HTTPError as error:
            if error.code == 429 and attempt < 2:
                time.sleep(min(30, float(error.headers.get('Retry-After') or 5)))
                continue
            return error.code
        except (urllib.error.URLError, OSError) as error:
            print(json.dumps({'discord': 'red', 'error': type(error).__name__}))
            return 0
    return 429


def send(hook, message):
    """Un mensaje con su botón de enlace; si Discord no acepta el botón, se manda sin él."""
    body = {'username': 'ZZAnime', 'avatar_url': ICON, 'embeds': message['embeds'], 'allowed_mentions': {'parse': []}}
    label, link = message['button']
    with_button = dict(body, components=[{'type': 1, 'components': [{'type': 2, 'style': 5, 'label': label, 'url': link}]}])
    status = post(hook + '?wait=true&with_components=true', with_button)
    if status == 400:
        status = post(hook + '?wait=true', body)
    if not 200 <= status < 300:
        print(json.dumps({'discord': 'http', 'status': status}))
        return False
    time.sleep(0.6)  # sin pasar el límite de Discord (5 mensajes cada 2 s por webhook)
    return True


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def editor_fichas(key):
    """Lista publicada de fichas del editor, o None si no se pudo leer. La llave nunca sigue una redirección."""
    request = urllib.request.Request(EDITOR + '/api/catalogue-all', headers={'User-Agent': 'ZZAnime-nube (discord_feed)', 'Accept': 'application/json'})
    request.add_unredirected_header('X-ZZ-Cloud', key)
    try:
        with urllib.request.build_opener(_NoRedirect()).open(request, timeout=30) as response:
            items = json.loads(response.read(16 * 1024 * 1024)).get('items')
        return items if isinstance(items, list) else None
    except Exception as error:  # red, 401, 429, JSON roto: se reintenta en la siguiente vuelta
        print(json.dumps({'fichas': 'sin catálogo', 'error': type(error).__name__}))
        return None


def ficha_row(item):
    """[id, título, tipo, año, sinopsis, portada, capítulos, publicada, números] o None si la ficha no es válida."""
    if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not UUID.match(item['id']):
        return None
    body = item.get('body')
    if not isinstance(body, dict) or not isinstance(body.get('title'), str) or not body['title'].strip() or body.get('kind') not in ('series', 'movie'):
        return None
    cover = body.get('cover') if isinstance(body.get('cover'), dict) else {}
    sha = cover.get('sha256') if isinstance(cover.get('sha256'), str) and SHA.match(cover['sha256']) else ''
    numbers = item.get('episodeNumbers') if isinstance(item.get('episodeNumbers'), list) else []
    numbers = sorted(set(n for n in numbers if isinstance(n, int) and not isinstance(n, bool) and 0 < n < 100000))
    chapters = len(numbers)
    year = body.get('year') if isinstance(body.get('year'), int) and 1900 <= body['year'] <= 2100 else 0
    synopsis = body.get('synopsis') if isinstance(body.get('synopsis'), str) else ''
    published = item.get('publishedAt') if isinstance(item.get('publishedAt'), str) else ''
    return [item['id'], body['title'].strip()[:200], body['kind'], year, synopsis.strip(), sha, chapters, published, numbers]


def published_ts(value):
    m = re.match(r'^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d{1,9})?(Z|[+-]\d\d:\d\d)$', value or '')
    if not m:
        return 0
    try:
        return int(datetime.datetime.fromisoformat(m.group(1) + ('+00:00' if m.group(2) == 'Z' else m.group(2))).timestamp())
    except (ValueError, OverflowError):
        return 0


def ficha_message(row):
    uid, title, kind, year, synopsis, sha, chapters, published = row[:8]
    link = FICHA_WEB + uid
    movie = kind == 'movie'
    text = synopsis if len(synopsis) <= 350 else synopsis[:347].rstrip() + '…'
    embed = {'author': {'name': 'Nueva película en ZZAnime' if movie else 'Nueva serie en ZZAnime'}, 'title': title[:256], 'url': link,
             'description': text or 'Ya disponible en ZZAnime: web, app móvil y app de TV.', 'color': COLOR,
             'footer': {'text': 'ZZAnime', 'icon_url': ICON}, 'fields': [{'name': '📖 Formato', 'value': 'Película' if movie else 'Serie', 'inline': True}]}
    if year:
        embed['fields'].append({'name': '📅 Año', 'value': str(year), 'inline': True})
    if chapters and not movie:
        embed['fields'].append({'name': '🎬 Capítulos', 'value': str(chapters), 'inline': True})
    if sha:
        embed['image'] = {'url': FICHA_IMG + uid + '/' + sha}
    when = published_ts(published)
    if when:
        embed['timestamp'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(when))
    return {'embeds': [embed], 'button': ('Ver película' if movie else 'Ver serie', link)}


def chapters_message(row, numbers):
    """Capítulos nuevos de una ficha del editor en un solo mensaje (como los de JK): «Capítulo 5» o «Capítulos 5–8»."""
    uid, title, sha = row[0], row[1], row[5]
    first, last = numbers[0], numbers[-1]
    if len(numbers) == 1:
        head = 'Capítulo %d' % first
    elif numbers == list(range(first, last + 1)):
        head = 'Capítulos %d–%d' % (first, last)
    else:
        head = '%d capítulos nuevos' % len(numbers)
    link = FICHA_WEB + uid + '/' + str(last)
    embed = {'author': {'name': 'Nuevo episodio publicado' if len(numbers) == 1 else 'Nuevos episodios publicados'},
             'title': (head + ' · ' + title)[:256], 'url': link,
             'description': 'Ya disponible en ZZAnime: web, app móvil y app de TV.', 'color': COLOR,
             'footer': {'text': 'ZZAnime', 'icon_url': ICON}}
    if sha:
        embed['image'] = {'url': FICHA_IMG + uid + '/' + sha}
    return {'embeds': [embed], 'button': ('Ver episodio', link)}


def announce_fichas(data, hook, now, sender, fichas):
    """Anuncia una sola vez las fichas nuevas del editor y, desde el 30/11 (Robin), los capítulos nuevos de las que ya
    había (tops = el capítulo más alto ya anunciado de cada ficha). Devuelve un texto corto para el registro."""
    path = data / 'discord-fichas.json'
    state = read_state(path, {})
    known = set(x for x in state.get('known', []) if isinstance(x, str)) if isinstance(state.get('known'), list) else None
    tops = state.get('tops') if isinstance(state.get('tops'), dict) else None
    tops = {k: v for k, v in tops.items() if isinstance(k, str) and isinstance(v, int)} if tops is not None else None
    checked = state.get('checked') if isinstance(state.get('checked'), (int, float)) else 0

    def save():
        path.write_text(json.dumps({'checked': int(now), 'known': sorted(known), 'tops': tops or {}}, sort_keys=True, separators=(',', ':')), encoding='utf-8')

    if known is not None and now - checked < FICHAS_EVERY:
        return 'no toca'
    if fichas is None:
        key = os.environ.get('ZZ_EDITOR_CLOUD_KEY', '').strip()
        if not key:
            return 'sin llave'
        fichas = lambda: editor_fichas(key)
    items = fichas()
    if not isinstance(items, list) or not items:
        if known is not None:  # se vuelve a probar dentro de 30 min, no en cada vuelta
            save()
        return 'sin catálogo'
    rows = [r for r in map(ficha_row, items) if r]
    ids = set(r[0] for r in rows)
    ready = [r for r in rows if r[6] > 0]
    absorbed = []
    if known is None:  # primera vez: lo de antes se da por anunciado, salvo la última publicada en 24 h (prueba)
        recent = sorted((r for r in rows if -3600 <= now - published_ts(r[7]) < FICHAS_FIRST_HOURS * 3600), key=lambda r: published_ts(r[7]))
        todo = [r for r in recent if r[6] > 0][-1:]
        waiting = set(r[0] for r in recent if r[6] == 0)  # recién subida sin capítulos: se anunciará al tenerlos
        known = ids - set(r[0] for r in todo) - waiting
        result = 'primera vez'
    else:
        new = sorted((r for r in ready if r[0] not in known), key=lambda r: published_ts(r[7]))
        if len(new) > FICHAS_FLOOD:
            known |= set(r[0] for r in new)
            absorbed, new = new, []
            result = 'importación sin anunciar'
        else:
            result = 'ok'
        todo = new[:FICHAS_PER_RUN]
    if tops is None:  # primera vez con capítulos: lo que ya hay se da por anunciado
        tops = {r[0]: r[8][-1] for r in ready if r[0] in known}
    for row in absorbed:  # importación: sus capítulos tampoco se anuncian
        tops[row[0]] = row[8][-1]
    sent = 0
    for row in todo:  # de la más antigua a la más nueva
        if not sender(hook, ficha_message(row)):
            break
        known.add(row[0])
        tops[row[0]] = row[8][-1]  # sus capítulos van dentro del anuncio de la serie
        sent += 1
    # Capítulos nuevos (más altos que el último anunciado) de las fichas ya conocidas; una que estaba vacía anuncia
    # sus primeros capítulos. Muchas fichas a la vez = importación: se apuntan sin anunciar.
    grown = []
    for row in ready:
        if row[0] not in known or row[2] == 'movie':
            continue
        fresh = [n for n in row[8] if n > tops.get(row[0], 0)]
        if fresh:
            grown.append((row, fresh))
    chapters = 0
    if len(grown) > FICHAS_FLOOD:
        for row, fresh in grown:
            tops[row[0]] = fresh[-1]
        result += ', capítulos de importación sin anunciar'
    else:
        for row, fresh in grown[:PER_RUN]:
            if not sender(hook, chapters_message(row, fresh)):
                break
            tops[row[0]] = fresh[-1]
            chapters += 1
    tops = {k: v for k, v in tops.items() if k in ids or k in known}
    save()
    return '%s, %d nuevas anunciadas, %d fichas con capítulos nuevos' % (result, sent, chapters)


def read_state(path, default):
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        return value if isinstance(value, type(default)) else default
    except (ValueError, OSError):
        return default


def main(data=None, hook=None, catalogue=None, now=None, sender=send, fichas=None):
    data = pathlib.Path(data or os.environ.get('ZZ_DATA', ''))
    hook = (hook if hook is not None else os.environ.get('ZZ_DISCORD_WEBHOOK', '')).strip()
    if not hook:
        print(json.dumps({'discord': 'sin webhook'}))
        return 0
    if not HOOK.match(hook):
        print(json.dumps({'discord': 'webhook no válido'}))
        return 0
    now = now if now is not None else time.time()
    index = newest_index(data)
    feed = current_feed(index)
    try:
        nuevas = announce_fichas(data, hook, now, sender, fichas)
    except OSError as error:  # nunca rompe los capítulos
        nuevas = 'error ' + type(error).__name__
    if not feed:
        print(json.dumps({'discord': 'sin feed', 'seriesNuevas': nuevas}))
        return 0
    meta = load_meta(catalogue or pathlib.Path(__file__).with_name('series-meta.json'))
    state_path = data / 'discord-posted.json'
    posted = read_state(state_path, {})
    announce, skip = pending(feed, posted)
    for row in skip:
        posted[row['url']] = int(now)
    sent = 0
    for row in reversed(announce):  # del más antiguo al más nuevo: el último queda abajo del todo
        if not sender(hook, episode_message(row, meta)):
            break
        posted[row['url']] = int(now)
        sent += 1
    posted = {u: t for u, t in posted.items() if isinstance(t, (int, float)) and now - t < KEEP_DAYS * 86400}
    state_path.write_text(json.dumps(posted, sort_keys=True, separators=(',', ':')), encoding='utf-8')

    daily = 'no toca'
    day = time.strftime('%Y-%m-%d', time.gmtime(now))
    daily_path = data / 'discord-daily.json'
    state = read_state(daily_path, {})
    recent = state.get('recent') if isinstance(state.get('recent'), dict) else {}
    if state.get('day') != day and time.gmtime(now).tm_hour >= DAILY_HOUR:
        url = pick_daily(meta, index, recent, day)
        if url and sender(hook, daily_message(url, meta[url], episodes_of(index, url))):
            recent[url] = int(now)
            recent = {u: t for u, t in recent.items() if isinstance(t, (int, float)) and now - t < DAILY_NO_REPEAT * 86400}
            daily_path.write_text(json.dumps({'day': day, 'recent': recent}, sort_keys=True, separators=(',', ':')), encoding='utf-8')
            daily = 'enviado'
        else:
            daily = 'pendiente'
    print(json.dumps({'discord': 'ok', 'enviados': sent, 'pendientes': len(announce) - sent, 'animeDelDia': daily, 'seriesNuevas': nuevas}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
