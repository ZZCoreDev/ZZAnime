"""30/11/2026 (Robin): anuncia en el canal #nuevos-capitulos de Discord los capítulos nuevos ya publicados.

Lee el índice que la app ya tiene (published-assets/indexes/*.bin, el feed de 7 días), compara con
discord-posted.json y manda solo los que faltan, con enlace a la web. El webhook es un secreto cifrado de GitHub
(ZZ_DISCORD_WEBHOOK): nunca se imprime. Si falta o Discord falla, no rompe la vuelta: se reintenta en la siguiente.
"""
import json, os, re, sys, time, urllib.request, urllib.error, pathlib

EPISODE = re.compile(r'^https://jkanime\.net/([a-z0-9][a-z0-9_.-]{0,150})/([1-9][0-9]{0,4})/$')
HOOK = re.compile(r'^https://(?:canary\.|ptb\.)?discord(?:app)?\.com/api/webhooks/[0-9]{5,30}/[A-Za-z0-9_-]{20,200}$')
FIRST_RUN = 3          # la primera vez solo los 3 más recientes; el resto se da por anunciado
PER_RUN = 10           # como mucho 10 por vuelta (un mensaje de Discord admite 10 tarjetas)
KEEP_DAYS = 10


def current_feed(data):
    """Episodes of the newest published index (the one the apps are reading now)."""
    best = None
    for path in (data / 'published-assets' / 'indexes').glob('*.bin'):
        try:
            index = json.loads(path.read_bytes())
        except (ValueError, OSError):
            continue
        if isinstance(index, dict) and isinstance(index.get('feed'), dict) and (best is None or str(index.get('createdAt', '')) > str(best.get('createdAt', ''))):
            best = index
    rows = (best or {}).get('feed', {}).get('episodes', [])
    return [r for r in rows if isinstance(r, dict) and isinstance(r.get('url'), str) and EPISODE.match(r['url'])]


def titles(path):
    try:
        rows = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
    except (ValueError, OSError):
        return {}
    out = {}
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and isinstance(row.get('url'), str) and isinstance(row.get('title'), str):
            out[row['url'].rstrip('/') + '/'] = row['title'].strip()[:200]
    return out


def card(url, names):
    slug, number = EPISODE.match(url).groups()
    title = names.get('https://jkanime.net/' + slug + '/') or slug.replace('-', ' ').title()
    return {'title': (title + ' · Capítulo ' + number)[:256], 'url': 'https://zzanime.uk/s/serie/' + slug + '/' + number,
            'description': 'Ya disponible en ZZAnime: web, app móvil y app de TV.', 'color': 0xF5A623}


def pending(feed, posted):
    """Feed is newest first. First run: only the newest FIRST_RUN; the rest is marked as already announced."""
    fresh = [r['url'] for r in feed if r['url'] not in posted]
    if not posted:
        return fresh[:FIRST_RUN], fresh[FIRST_RUN:]
    return fresh[:PER_RUN], []


def send(hook, cards):
    body = json.dumps({'username': 'ZZAnime', 'embeds': list(reversed(cards)), 'allowed_mentions': {'parse': []}}).encode()
    request = urllib.request.Request(hook + '?wait=true', data=body, method='POST',
                                     headers={'Content-Type': 'application/json', 'User-Agent': 'ZZAnime-nube (discord_feed)'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return 200 <= response.status < 300
        except urllib.error.HTTPError as error:
            if error.code == 429 and attempt < 2:
                time.sleep(min(30, float(error.headers.get('Retry-After') or 5)))
                continue
            print(json.dumps({'discord': 'http', 'status': error.code}))
            return False
        except (urllib.error.URLError, OSError) as error:
            print(json.dumps({'discord': 'red', 'error': type(error).__name__}))
            return False
    return False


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
    state_path = data / 'discord-posted.json'
    try:
        posted = json.loads(state_path.read_text(encoding='utf-8'))
        if not isinstance(posted, dict):
            posted = {}
    except (ValueError, OSError):
        posted = {}
    feed = current_feed(data)
    if not feed:
        print(json.dumps({'discord': 'sin feed'}))
        return 0
    announce, skip = pending(feed, posted)
    for url in skip:
        posted[url] = int(now)
    sent = 0
    if announce:
        names = titles(catalogue or pathlib.Path(__file__).with_name('catalogue.json'))
        if sender(hook, [card(u, names) for u in announce]):
            for url in announce:
                posted[url] = int(now)
            sent = len(announce)
    posted = {u: t for u, t in posted.items() if isinstance(t, (int, float)) and now - t < KEEP_DAYS * 86400}
    state_path.write_text(json.dumps(posted, sort_keys=True, separators=(',', ':')), encoding='utf-8')
    print(json.dumps({'discord': 'ok', 'enviados': sent, 'pendientes': max(0, len(announce) - sent)}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
