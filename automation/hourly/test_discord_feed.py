"""30/11/2026: el aviso de #nuevos-capitulos manda solo lo nuevo, sin repetir, con portada y botón; «Anime del día»
una vez al día sin repetir; y nunca rompe la vuelta."""
import hashlib, json, pathlib, tempfile, time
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
print('test_discord_feed: OK')
