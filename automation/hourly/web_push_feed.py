"""10/12/2026 (Robin «Sí, las tres»): avisos de capítulo nuevo en la web.

Lee el mismo feed que el aviso de Discord (el índice publicado que ya tienen las apps) y manda al editor los capítulos
que aún no se habían avisado (POST /api/cloud/web-push con la llave de la nube ZZ_EDITOR_CLOUD_KEY, que nunca se
imprime ni sigue redirecciones). El editor decide a qué navegadores avisar (Mi lista, sin ver, 6 al día como mucho).
La primera vez da todo por avisado (no inunda a nadie). Si el editor falla, se reintenta en la siguiente vuelta.
"""
import json, os, pathlib, sys, time, urllib.request
from discord_feed import newest_index, current_feed, load_meta, read_state, EDITOR, EPISODE, _NoRedirect

PER_RUN = 40
KEEP_DAYS = 10


def post(key, episodes):
    """Respuesta del editor ({'sent': …}) o None si no se pudo."""
    body = json.dumps({'episodes': episodes}).encode()
    request = urllib.request.Request(EDITOR + '/api/cloud/web-push', data=body, method='POST',
                                     headers={'User-Agent': 'ZZAnime-nube (web_push_feed)', 'Content-Type': 'application/json'})
    request.add_unredirected_header('X-ZZ-Cloud', key)
    try:
        with urllib.request.build_opener(_NoRedirect()).open(request, timeout=60) as response:
            data = json.loads(response.read(64 * 1024))
        return data if isinstance(data, dict) and 'error' not in data else None
    except Exception as error:  # red, 401, 5xx: se reintenta en la siguiente vuelta
        print(json.dumps({'avisosWeb': 'sin respuesta', 'error': type(error).__name__}))
        return None


def main(data=None, catalogue=None, now=None, sender=post):
    data = pathlib.Path(data or os.environ.get('ZZ_DATA', ''))
    key = os.environ.get('ZZ_EDITOR_CLOUD_KEY', '').strip()
    if not key:
        print(json.dumps({'avisosWeb': 'sin llave'}))
        return 0
    now = now if now is not None else time.time()
    feed = current_feed(newest_index(data))
    path = data / 'web-push-sent.json'
    sent = read_state(path, {})
    if not feed:
        print(json.dumps({'avisosWeb': 'sin feed'}))
        return 0
    if not sent:
        sent = {r['url']: int(now) for r in feed}
        result = {'avisosWeb': 'primera vuelta', 'conocidos': len(sent)}
    else:
        fresh = [r for r in feed if r['url'] not in sent][:PER_RUN]
        result = {'avisosWeb': 'nada nuevo'}
        if fresh:
            meta = load_meta(catalogue or pathlib.Path(__file__).with_name('series-meta.json'))
            episodes = []
            for r in fresh:
                slug = EPISODE.match(r['url']).group(1)
                m = meta.get('https://jkanime.net/' + slug + '/')
                episodes.append({'url': r['url'], 'title': (m[0] if m and m[0] else '')[:120]})
            answer = sender(key, episodes)
            if answer is not None:
                for r in fresh:
                    sent[r['url']] = int(now)
                result = {'avisosWeb': 'enviado', 'capitulos': len(fresh),
                          'navegadores': answer.get('sent', 0) if isinstance(answer.get('sent'), int) else 0}
            else:
                result = {'avisosWeb': 'reintento', 'capitulos': len(fresh)}
    sent = {u: t for u, t in sent.items() if isinstance(t, (int, float)) and now - t < KEEP_DAYS * 86400}
    path.write_text(json.dumps(sent, sort_keys=True, separators=(',', ':')), encoding='utf-8')
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    sys.exit(main())
