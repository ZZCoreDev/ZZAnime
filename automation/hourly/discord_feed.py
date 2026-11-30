"""30/11/2026 (Robin): anuncia en el canal #nuevos-capitulos de Discord los capítulos nuevos ya publicados.

Lee el índice que la app ya tiene (published-assets/indexes/*.bin, el feed de 7 días), compara con
discord-posted.json y manda solo los que faltan, con portada, enlace a la web y botón «Ver episodio».
Una vez al día (desde las 17:00 UTC) manda también «Anime del día» con una serie del catálogo, sin repetir en 120 días.
Portadas y sinopsis salen de series-meta.json (copia del buscador del editor; las portadas son públicas en
portadas.zzanime.uk). El webhook es un secreto cifrado de GitHub (ZZ_DISCORD_WEBHOOK): nunca se imprime.
Si falta o Discord falla, no rompe la vuelta: se reintenta en la siguiente.
"""
import hashlib, json, os, re, sys, time, urllib.request, urllib.error, pathlib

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


def read_state(path, default):
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        return value if isinstance(value, type(default)) else default
    except (ValueError, OSError):
        return default


def main(data=None, hook=None, catalogue=None, now=None, sender=send):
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
    if not feed:
        print(json.dumps({'discord': 'sin feed'}))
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
    print(json.dumps({'discord': 'ok', 'enviados': sent, 'pendientes': len(announce) - sent, 'animeDelDia': daily}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
