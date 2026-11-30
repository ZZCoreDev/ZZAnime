"""30/11/2026: el aviso de #nuevos-capitulos manda solo lo nuevo, sin repetir, con portada y botón; «Anime del día»
una vez al día sin repetir; y nunca rompe la vuelta."""
import hashlib, json, os, pathlib, tempfile, time
os.environ.pop('ZZ_EDITOR_CLOUD_KEY', None)  # las pruebas nunca van a la red
import discord_feed as d

HOOK = 'https://discord.com/api/webhooks/1234567890/' + 'a' * 60
OP = 'https://jkanime.net/one-piece/'
POSTER = 'e' * 64 + '.jpg'
SYN = 'Una historia épica de piratas donde Luffy busca el tesoro más grande del mundo con su tripulación de amigos.'


def setup(feed_urls, posted=None):
    tmp = pathlib.Path(tempfile.mkdtemp())
    (tmp / 'published-assets' / 'indexes').mkdir(parents=True)
    series = {hashlib.sha256(OP.encode()).hexdigest(): {'episodes': 1100}}
    index = {'schema': 1, 'createdAt': '2026-11-30T12:00:00Z', 'series': series,
             'feed': {'schema': 1, 'episodes': [{'url': u, 'number': 1, 'firstSeenAt': '2026-11-30T11:00:00.5Z'} for u in feed_urls]}}
    (tmp / 'published-assets' / 'indexes' / ('a' * 64 + '.bin')).write_bytes(json.dumps(index).encode())
    old = {'schema': 1, 'createdAt': '2026-11-01T00:00:00Z', 'feed': {'schema': 1, 'episodes': [{'url': 'https://jkanime.net/vieja/1/'}]}}
    (tmp / 'published-assets' / 'indexes' / ('b' * 64 + '.bin')).write_bytes(json.dumps(old).encode())
    if posted is not None:
        (tmp / 'discord-posted.json').write_text(json.dumps(posted))
    cat = tmp / 'series-meta.json'
    cat.write_text(json.dumps({OP: ['One Piece', POSTER, '1999', 'Serie', SYN],
                               'https://jkanime.net/sin-portada/': ['Sin Portada', '', '2020', 'OVA', SYN]}))
    return tmp, cat


class Sender:
    def __init__(self, ok=True):
        self.calls, self.ok = [], ok

    def __call__(self, hook, message):
        self.calls.append(message)
        return self.ok

    def titles(self):
        return [m['embeds'][0]['title'] for m in self.calls]


MORNING = 1_780_000_000 - 10 * 3600   # 10:26 UTC: aún no toca «Anime del día»
EVENING = 1_780_000_000               # 20:26 UTC
assert time.gmtime(MORNING).tm_hour < d.DAILY_HOUR <= time.gmtime(EVENING).tm_hour
feed = ['https://jkanime.net/one-piece/%d/' % n for n in range(20, 10, -1)]

# Primera vez: solo los 3 más recientes, del más antiguo al más nuevo, con portada, botón y fecha.
tmp, cat = setup(feed)
s = Sender()
d.main(tmp, HOOK, cat, MORNING, s)
assert s.titles() == ['Capítulo 18 · One Piece', 'Capítulo 19 · One Piece', 'Capítulo 20 · One Piece'], s.titles()
e = s.calls[-1]['embeds'][0]
assert e['url'] == 'https://zzanime.uk/s/serie/one-piece/20' and e['author']['name'] == 'Nuevo episodio publicado'
assert e['image']['url'] == 'https://portadas.zzanime.uk/posters/' + POSTER and e['footer']['text'] == 'ZZAnime'
assert e['timestamp'] == '2026-11-30T11:00:00.5Z'
assert s.calls[-1]['button'] == ('Ver episodio', 'https://zzanime.uk/s/serie/one-piece/20')
assert len(json.loads((tmp / 'discord-posted.json').read_text())) == 10
# Segunda vuelta sin novedades: no manda nada. Usa el índice más nuevo, no el viejo.
s2 = Sender()
d.main(tmp, HOOK, cat, MORNING + 300, s2)
assert s2.calls == []

# Llega uno nuevo de una serie sin datos: se manda solo ese, sin imagen y con el nombre sacado de la dirección.
tmp, cat = setup(['https://jkanime.net/un-show-nuevo/3/'] + feed, posted={u: MORNING for u in feed})
s = Sender()
d.main(tmp, HOOK, cat, MORNING, s)
assert s.titles() == ['Capítulo 3 · Un Show Nuevo'] and 'image' not in s.calls[0]['embeds'][0]

# Si Discord falla, no se marca: se reintenta en la siguiente vuelta.
tmp, cat = setup(['https://jkanime.net/otro/1/'] + feed, posted={u: MORNING for u in feed})
d.main(tmp, HOOK, cat, MORNING, Sender(ok=False))
assert 'https://jkanime.net/otro/1/' not in json.loads((tmp / 'discord-posted.json').read_text())
s = Sender()
d.main(tmp, HOOK, cat, MORNING + 300, s)
assert len(s.calls) == 1

# Como mucho 10 por vuelta.
many = ['https://jkanime.net/serie-%d/1/' % n for n in range(15)]
tmp, cat = setup(many, posted={'https://jkanime.net/x/1/': MORNING})
s = Sender()
d.main(tmp, HOOK, cat, MORNING, s)
assert len(s.calls) == 10

# «Anime del día»: por la tarde, una sola vez al día, con portada, sinopsis y capítulos; solo series que la app tiene.
tmp, cat = setup(feed, posted={u: EVENING for u in feed})
s = Sender()
d.main(tmp, HOOK, cat, EVENING, s)
assert len(s.calls) == 1, s.titles()
e = s.calls[0]['embeds'][0]
assert e['author']['name'] == 'Anime del día · Serie' and e['title'] == 'One Piece' and e['description'] == SYN
assert {'name': '🎬 Capítulos', 'value': '1100', 'inline': True} in e['fields'] and e['thumbnail']['url'].endswith(POSTER)
assert s.calls[0]['button'] == ('Ver en ZZAnime', 'https://zzanime.uk/s/serie/one-piece')
s = Sender()
d.main(tmp, HOOK, cat, EVENING + 300, s)
assert s.calls == []
# Al día siguiente no repite la misma serie (y si no queda ninguna, no manda nada).
s = Sender()
d.main(tmp, HOOK, cat, EVENING + 86400, s)
assert s.calls == []
# Si Discord falla, se reintenta en la siguiente vuelta del mismo día.
tmp, cat = setup(feed, posted={u: EVENING for u in feed})
d.main(tmp, HOOK, cat, EVENING, Sender(ok=False))
s = Sender()
d.main(tmp, HOOK, cat, EVENING + 300, s)
assert len(s.calls) == 1

# Sin webhook o con uno raro: no hace nada y no rompe.
tmp, cat = setup(feed)
s = Sender()
assert d.main(tmp, '', cat, EVENING, s) == 0 and s.calls == []
assert d.main(tmp, 'https://evil.example/api/webhooks/1/abc', cat, EVENING, s) == 0 and s.calls == []
# Direcciones que no son capítulos se ignoran.
tmp, cat = setup(['https://evil.example/x/1/', 'javascript:alert(1)'])
s = Sender()
d.main(tmp, HOOK, cat, MORNING, s)
assert s.calls == []
# Lo anunciado hace más de 10 días se olvida.
tmp, cat = setup(feed[:1], posted={'https://jkanime.net/antigua/1/': MORNING - 11 * 86400, feed[0]: MORNING})
d.main(tmp, HOOK, cat, MORNING, Sender())
assert 'https://jkanime.net/antigua/1/' not in json.loads((tmp / 'discord-posted.json').read_text())
# Portadas con nombres raros se descartan.
assert d.load_meta(cat)[OP][1] == POSTER
bad = cat.parent / 'bad.json'
bad.write_text(json.dumps({OP: ['One Piece', '../x.jpg', '1999', 'Serie', SYN]}))
assert d.load_meta(bad)[OP][1] == ''
# El archivo real de la nube se carga y tiene portadas.
real = d.load_meta(pathlib.Path(d.__file__).with_name('series-meta.json'))
assert len(real) > 4000 and real[OP][1]

# ---- Series nuevas del editor (30/11, «Chicho Terremoto») ----
def ficha(n, title, kind='series', chapters=(1, 2), at='2026-11-01T10:00:00.123456+00:00', sha='c' * 64):
    body = {'title': title, 'kind': kind, 'synopsis': SYN, 'year': 1981, 'cover': {'sha256': sha}}
    row = {'id': '%08d-0000-4000-8000-000000000000' % n, 'version': 'f' * 64, 'publishedAt': at, 'body': body}
    if chapters:
        row['episodeNumbers'] = list(chapters)
    return row

NOW = MORNING  # sin «Anime del día» por medio
RECENT = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(NOW - 3600))
assert d.published_ts('2026-11-30T10:00:00Z') == d.published_ts('2026-11-30T12:00:00.123456789+02:00') > 0
assert d.published_ts('ayer') == 0
old = [ficha(i, 'Vieja %d' % i) for i in range(1, 4)]
chicho = ficha(10, 'Chicho Terremoto', at=RECENT)
empty_recent = ficha(11, 'Sin capítulos', chapters=(), at=RECENT)
bad = [{'id': '../x', 'body': {}}, ficha(12, 'Rara', kind='juego'), 'x']
calls = []
def getter(items):
    def get():
        calls.append(1)
        return items
    return get
fstate = lambda tmp: json.loads((tmp / 'discord-fichas.json').read_text())

# Primera vez: lo antiguo se da por conocido; solo la última publicada en 24 h (Chicho) sale, con portada y botón.
tmp, cat = setup(feed, posted={u: NOW for u in feed})
s = Sender()
d.main(tmp, HOOK, cat, NOW, s, getter(old + [chicho, empty_recent] + bad))
assert s.titles() == ['Chicho Terremoto'], s.titles()
e = s.calls[0]['embeds'][0]
assert e['author']['name'] == 'Nueva serie en ZZAnime' and e['url'] == d.FICHA_WEB + chicho['id']
assert e['image']['url'] == 'https://editor.zzanime.uk/api/images/' + chicho['id'] + '/' + 'c' * 64
assert e['timestamp'] == RECENT and s.calls[0]['button'] == ('Ver serie', d.FICHA_WEB + chicho['id'])
assert {'name': '🎬 Capítulos', 'value': '2', 'inline': True} in e['fields']
assert set(fstate(tmp)['known']) == {f['id'] for f in old + [chicho]}  # la recién subida sin capítulos espera
# Antes de 30 min no vuelve a pedir la lista al editor.
calls.clear(); s = Sender()
d.main(tmp, HOOK, cat, NOW + 600, s, getter(old + [chicho]))
assert calls == [] and s.calls == []
# Después: solo la nueva con capítulos; una nueva sin capítulos espera a tenerlos; nada se repite.
nueva, vacia = ficha(20, 'Nueva'), ficha(21, 'Vacía', chapters=())
s = Sender()
d.main(tmp, HOOK, cat, NOW + 1900, s, getter(old + [chicho, nueva, vacia]))
assert s.titles() == ['Nueva'] and vacia['id'] not in fstate(tmp)['known']
s = Sender()
d.main(tmp, HOOK, cat, NOW + 3800, s, getter(old + [chicho, nueva, ficha(21, 'Vacía')]))
assert s.titles() == ['Vacía']
s = Sender()
d.main(tmp, HOOK, cat, NOW + 5700, s, getter(old + [chicho, nueva, ficha(21, 'Vacía')]))
assert s.calls == []
# Si Discord falla, se reintenta en la siguiente mirada; si el editor no responde, no rompe nada.
peli = ficha(30, 'Peli', kind='movie', chapters=(1,))
d.main(tmp, HOOK, cat, NOW + 7600, Sender(ok=False), getter(old + [peli]))
assert peli['id'] not in fstate(tmp)['known']
d.main(tmp, HOOK, cat, NOW + 9500, Sender(), getter(None))
assert fstate(tmp)['checked'] == NOW + 9500
s = Sender()
d.main(tmp, HOOK, cat, NOW + 11400, s, getter(old + [peli]))
e = s.calls[0]['embeds'][0]
assert e['author']['name'] == 'Nueva película en ZZAnime' and s.calls[0]['button'][0] == 'Ver película'
assert not any(f['name'] == '🎬 Capítulos' for f in e['fields'])
# Una importación de golpe (más de 20) no inunda el canal.
many = [ficha(100 + i, 'Importada %d' % i) for i in range(25)]
s = Sender()
d.main(tmp, HOOK, cat, NOW + 13300, s, getter(old + many))
assert s.calls == [] and all(f['id'] in fstate(tmp)['known'] for f in many)
# Primera vez sin nada reciente: no anuncia nada. Sin llave: no pide nada.
tmp, cat = setup([])
s = Sender()
d.main(tmp, HOOK, cat, NOW, s, getter(old))
assert s.calls == [] and len(fstate(tmp)['known']) == 3
tmp, cat = setup([])
assert d.announce_fichas(tmp, HOOK, NOW, Sender(), None) == 'sin llave'
# ---- Capítulos nuevos de las fichas del editor (30/11) ----
# Estado como el de la nube hoy (sin «tops»): lo que ya hay se da por anunciado, sin mensajes.
v1, hueca, peli2 = ficha(1, 'Vieja 1', chapters=(1, 2)), ficha(2, 'Hueca', chapters=()), ficha(3, 'Peli 2', kind='movie', chapters=(1,))
tmp, cat = setup([])
(tmp / 'discord-fichas.json').write_text(json.dumps({'checked': 0, 'known': [v1['id'], hueca['id'], peli2['id']]}))
s = Sender()
d.main(tmp, HOOK, cat, NOW, s, getter([v1, hueca, peli2]))
assert s.calls == [] and fstate(tmp)['tops'] == {v1['id']: 2, peli2['id']: 1}
t = NOW
def ronda(items, ok=True):
    global t
    t += 1900
    s = Sender(ok)
    d.main(tmp, HOOK, cat, t, s, getter(items))
    return s
s = ronda([ficha(1, 'Vieja 1', chapters=(1, 2, 3)), hueca, peli2])
assert s.titles() == ['Capítulo 3 · Vieja 1'], s.titles()
e = s.calls[0]['embeds'][0]
assert e['url'] == d.FICHA_WEB + v1['id'] + '/3' and e['author']['name'] == 'Nuevo episodio publicado'
assert e['image']['url'] == d.FICHA_IMG + v1['id'] + '/' + 'c' * 64 and s.calls[0]['button'] == ('Ver episodio', e['url'])
assert ronda([ficha(1, 'Vieja 1', chapters=(1, 2, 3)), hueca, peli2]).calls == []  # no repite
s = ronda([ficha(1, 'Vieja 1', chapters=range(1, 7)), ficha(2, 'Hueca', chapters=(1, 2)), ficha(3, 'Peli 2', kind='movie', chapters=(1, 2))])
assert sorted(s.titles()) == ['Capítulos 1–2 · Hueca', 'Capítulos 4–6 · Vieja 1'], s.titles()  # la película no
assert s.calls[0]['embeds'][0]['author']['name'] == 'Nuevos episodios publicados'
assert ronda([ficha(1, 'Vieja 1', chapters=(1, 2, 3, 4, 5, 6, 8, 10))], ok=False).calls  # Discord falla: se reintenta
assert ronda([ficha(1, 'Vieja 1', chapters=(1, 2, 3, 4, 5, 6, 8, 10))]).titles() == ['2 capítulos nuevos · Vieja 1']
# Serie nueva: sus capítulos van en su anuncio, no se repiten como capítulos.
s = ronda([ficha(40, 'Recién', chapters=(1, 2, 3))])
assert s.titles() == ['Recién']
assert ronda([ficha(40, 'Recién', chapters=(1, 2, 3))]).calls == []
# Muchas fichas con capítulos a la vez (importación) no inundan el canal.
lote = [ficha(200 + i, 'Lote %d' % i) for i in range(25)]
assert ronda(lote).calls == []  # 25 series de golpe: importación, sin anunciar
assert ronda([ficha(200 + i, 'Lote %d' % i, chapters=(1, 2, 3)) for i in range(25)]).calls == []
assert all(fstate(tmp)['tops'][f['id']] == 3 for f in lote)
assert ronda([ficha(200, 'Lote 0', chapters=(1, 2, 3, 4))]).titles() == ['Capítulo 4 · Lote 0']  # luego, normal
print('test_discord_feed: OK')
