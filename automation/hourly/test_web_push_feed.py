"""10/12/2026: avisos web desde la nube: la primera vez no avisa de lo viejo, luego solo lo nuevo, una vez, y reintenta."""
import json, os, pathlib, tempfile
os.environ['ZZ_EDITOR_CLOUD_KEY'] = 'llave-de-prueba'  # nunca va a la red: el envío es simulado
import web_push_feed as w

OP = 'https://jkanime.net/one-piece/'


def setup(urls, sent=None):
    tmp = pathlib.Path(tempfile.mkdtemp())
    (tmp / 'published-assets' / 'indexes').mkdir(parents=True)
    index = {'schema': 1, 'createdAt': '2026-12-10T12:00:00Z', 'feed': {'schema': 1, 'episodes': [{'url': u, 'number': 1} for u in urls]}}
    (tmp / 'published-assets' / 'indexes' / ('a' * 64 + '.bin')).write_bytes(json.dumps(index).encode())
    if sent is not None:
        (tmp / 'web-push-sent.json').write_text(json.dumps(sent))
    cat = tmp / 'series-meta.json'
    cat.write_text(json.dumps({OP: ['One Piece', '', '1999', 'Serie', 'x']}))
    return tmp, cat


class Sender:
    def __init__(self, ok=True):
        self.calls, self.ok = [], ok

    def __call__(self, key, episodes):
        self.calls.append((key, episodes))
        return {'sent': 2} if self.ok else None


def test_primera_vuelta_no_avisa():
    tmp, cat = setup([OP + '1120/', OP + '1119/'])
    s = Sender()
    w.main(tmp, cat, 1000, s)
    assert s.calls == []
    assert set(json.loads((tmp / 'web-push-sent.json').read_text())) == {OP + '1120/', OP + '1119/'}


def test_solo_lo_nuevo_una_vez_y_con_titulo():
    tmp, cat = setup([OP + '1121/', 'https://jkanime.net/otra/3/', OP + '1120/'], {OP + '1120/': 900})
    s = Sender()
    w.main(tmp, cat, 1000, s)
    assert s.calls == [('llave-de-prueba', [{'url': OP + '1121/', 'title': 'One Piece'}, {'url': 'https://jkanime.net/otra/3/', 'title': ''}])]
    w.main(tmp, cat, 1001, s)
    assert len(s.calls) == 1, 'no repite'


def test_si_el_editor_falla_se_reintenta():
    tmp, cat = setup([OP + '1121/', OP + '1120/'], {OP + '1120/': 900})
    w.main(tmp, cat, 1000, Sender(ok=False))
    assert OP + '1121/' not in json.loads((tmp / 'web-push-sent.json').read_text())
    s = Sender()
    w.main(tmp, cat, 1060, s)
    assert len(s.calls) == 1


def test_sin_llave_no_hace_nada():
    tmp, cat = setup([OP + '1121/'], {OP + '1120/': 900})
    os.environ['ZZ_EDITOR_CLOUD_KEY'] = ''
    try:
        s = Sender()
        assert w.main(tmp, cat, 1000, s) == 0 and s.calls == []
    finally:
        os.environ['ZZ_EDITOR_CLOUD_KEY'] = 'llave-de-prueba'


if __name__ == '__main__':
    for name, fn in list(globals().items()):
        if name.startswith('test_'):
            fn()
    print('web_push_feed: correcto')
