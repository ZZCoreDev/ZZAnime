"""30/11/2026: el aviso de #nuevos-capitulos manda solo lo nuevo, sin repetir, y nunca rompe la vuelta."""
import json, pathlib, tempfile
import discord_feed as d

HOOK = 'https://discord.com/api/webhooks/1234567890/' + 'a' * 60


def setup(feed_urls, posted=None):
    tmp = pathlib.Path(tempfile.mkdtemp())
    (tmp / 'published-assets' / 'indexes').mkdir(parents=True)
    index = {'schema': 1, 'createdAt': '2026-11-30T12:00:00Z', 'feed': {'schema': 1, 'episodes': [{'url': u, 'number': 1} for u in feed_urls]}}
    (tmp / 'published-assets' / 'indexes' / ('a' * 64 + '.bin')).write_bytes(json.dumps(index).encode())
    old = {'schema': 1, 'createdAt': '2026-11-01T00:00:00Z', 'feed': {'schema': 1, 'episodes': [{'url': 'https://jkanime.net/vieja/1/'}]}}
    (tmp / 'published-assets' / 'indexes' / ('b' * 64 + '.bin')).write_bytes(json.dumps(old).encode())
    if posted is not None:
        (tmp / 'discord-posted.json').write_text(json.dumps(posted))
    cat = tmp / 'catalogue.json'
    cat.write_text(json.dumps([{'url': 'https://jkanime.net/one-piece/', 'title': 'One Piece'}]))
    return tmp, cat


class Sender:
    def __init__(self, ok=True):
        self.calls, self.ok = [], ok

    def __call__(self, hook, cards):
        self.calls.append(cards)
        return self.ok


NOW = 1_780_000_000
feed = ['https://jkanime.net/one-piece/%d/' % n for n in range(20, 10, -1)]

# Primera vez: solo los 3 más recientes; el resto queda como anunciado.
tmp, cat = setup(feed)
s = Sender()
d.main(tmp, HOOK, cat, NOW, s)
assert len(s.calls) == 1 and [c['title'] for c in s.calls[0]] == ['One Piece · Capítulo 20', 'One Piece · Capítulo 19', 'One Piece · Capítulo 18']
assert s.calls[0][0]['url'] == 'https://zzanime.uk/s/serie/one-piece/20'
assert len(json.loads((tmp / 'discord-posted.json').read_text())) == 10
# Segunda vuelta sin novedades: no manda nada. Usa el índice más nuevo, no el viejo.
s2 = Sender()
d.main(tmp, HOOK, cat, NOW + 300, s2)
assert s2.calls == []

# Llega uno nuevo: se manda solo ese.
tmp, cat = setup(['https://jkanime.net/un-show-nuevo/3/'] + feed, posted={u: NOW for u in feed})
s = Sender()
d.main(tmp, HOOK, cat, NOW, s)
assert [c['title'] for c in s.calls[0]] == ['Un Show Nuevo · Capítulo 3']

# Si Discord falla, no se marca: se reintenta en la siguiente vuelta.
tmp, cat = setup(['https://jkanime.net/otro/1/'] + feed, posted={u: NOW for u in feed})
d.main(tmp, HOOK, cat, NOW, Sender(ok=False))
assert 'https://jkanime.net/otro/1/' not in json.loads((tmp / 'discord-posted.json').read_text())
s = Sender()
d.main(tmp, HOOK, cat, NOW + 300, s)
assert len(s.calls) == 1

# Como mucho 10 por vuelta.
many = ['https://jkanime.net/serie-%d/1/' % n for n in range(15)]
tmp, cat = setup(many, posted={'https://jkanime.net/x/1/': NOW})
s = Sender()
d.main(tmp, HOOK, cat, NOW, s)
assert len(s.calls[0]) == 10

# Sin webhook o con uno raro: no hace nada y no rompe.
tmp, cat = setup(feed)
s = Sender()
assert d.main(tmp, '', cat, NOW, s) == 0 and s.calls == []
assert d.main(tmp, 'https://evil.example/api/webhooks/1/abc', cat, NOW, s) == 0 and s.calls == []
# Direcciones que no son capítulos se ignoran.
tmp, cat = setup(['https://evil.example/x/1/', 'javascript:alert(1)'])
s = Sender()
d.main(tmp, HOOK, cat, NOW, s)
assert s.calls == []
# Lo anunciado hace más de 10 días se olvida.
tmp, cat = setup(feed[:1], posted={'https://jkanime.net/antigua/1/': NOW - 11 * 86400, feed[0]: NOW})
d.main(tmp, HOOK, cat, NOW, Sender())
assert 'https://jkanime.net/antigua/1/' not in json.loads((tmp / 'discord-posted.json').read_text())
print('test_discord_feed: OK')
