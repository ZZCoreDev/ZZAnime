"""Pruebas sin red de series_backdrops.py: python3 -m unittest test_series_backdrops"""
import io, json, pathlib, tempfile, time, unittest
from PIL import Image
import series_backdrops as B
def jpg(w, h, liso=False):
    im = Image.new('RGB', (w, h), (90, 40, 20))
    if not liso: im.paste((250, 240, 200), (w // 2, 0, w, h))
    o = io.BytesIO(); im.save(o, 'JPEG'); return o.getvalue()
FAN = 'https://artworks.thetvdb.com/banners/series/1/backgrounds/a.jpg'
def media(i, title, adult=False, genres=(), nudity=0, year=2026):
    return {'id': i, 'isAdult': adult, 'genres': list(genres), 'tags': [{'name': 'Nudity', 'rank': nudity}], 'title': {'romaji': title, 'english': None, 'native': None}, 'synonyms': [], 'startDate': {'year': year}}
def net(found, img=None, fan=FAN):
    def get(url, data=None):
        if url == 'https://graphql.anilist.co':
            q = json.loads(data); return json.dumps({'data': {'Media': found[0]} if 'Media(id' in q['query'] else {'Page': {'media': found}}}).encode()
        if 'ani.zip' in url: return json.dumps({'images': [{'coverType': 'Fanart', 'url': fan}]}).encode()
        return img if url == fan else None
    return get
class T(unittest.TestCase):
    def test_exact_single_title_only(self):
        self.assertEqual(B.anilist('s', 'Kaiju', 2026, {}, net([media(5, 'Kaiju')])), (5, False))
        self.assertEqual(B.anilist('s', 'Kaiju', 2026, {}, net([media(5, 'Kaiju'), media(6, 'Kaiju')])), (None, None))
        self.assertEqual(B.anilist('s', 'Kaiju', 2026, {}, net([media(5, 'Kaiju 2')])), (None, None))
        self.assertEqual(B.anilist('s', 'Kaiju', 2020, {}, net([media(5, 'Kaiju')])), (None, None))
    def test_delicate_series_get_nothing(self):
        for m in (media(5, 'K', adult=True), media(5, 'K', genres=['Ecchi']), media(5, 'K', nudity=60)):
            self.assertEqual(B.anilist('s', 'K', None, {'s': 5}, net([m])), (5, True))
    def test_size_shape_and_blocked(self):
        self.assertTrue(B.backdrop(5, net([], jpg(1920, 1080)))[:4] == b'RIFF')
        self.assertIsNone(B.backdrop(5, net([], jpg(1000, 562))))
        self.assertIsNone(B.backdrop(5, net([], jpg(1920, 400))))
        self.assertIsNone(B.backdrop(5, net([], jpg(1920, 1080), fan='http://evil/a.jpg')))
    def test_banner_when_no_fanart(self):
        u = 'https://s4.anilist.co/file/anilistcdn/media/anime/banner/5-abc.jpg'
        def get(img, url=u): return lambda x, d=None: json.dumps({'data': {'Media': {'bannerImage': url}}}).encode() if 'graphql' in x else img if x == url else None
        b = B.banner(5, get(jpg(1900, 400))); self.assertEqual(Image.open(io.BytesIO(b)).size, (1900, 400)); self.assertTrue(b[:4] == b'RIFF')
        for g in (get(jpg(900, 200)), get(jpg(1900, 400, True)), get(b'x'), get(jpg(1900, 400), 'http://evil/a.jpg'), get(None, None)): self.assertIsNone(B.banner(5, g))
        box = pathlib.Path(tempfile.mkdtemp()); B.save(box / 'candidates.json', [['uno', 'Uno', 2026]])
        def todo(x, d=None):
            if 'ani.zip' in x: return b'{"images":[]}'
            return net([media(5, 'Uno')])(x, d) if d and b'bannerImage' not in d else get(jpg(1900, 400))(x, d)
        B.work(box, 1, todo); self.assertEqual(B.read(box / 'series-backdrops.json', {})['items']['uno']['state'], 'ok')
    def test_round_trip_and_retry(self):
        d, box, now = pathlib.Path(tempfile.mkdtemp()), pathlib.Path(tempfile.mkdtemp()), int(time.time())
        B.save(box / 'candidates.json', [['uno', 'Uno', 2026], ['dos', 'Dos', 2026]])
        get = lambda url, data=None: net([media(5, 'Uno')], jpg(1920, 1080))(url, data) if b'Uno' in (data or b'') or 'ani.zip' in url or url == FAN else json.dumps({'data': {'Page': {'media': []}}}).encode()
        B.work(box, now, get); (box / 'series-backdrops' / 'malo.webp').write_bytes(b'RIFF0000WEBPx')
        s = B.read(box / 'series-backdrops.json', {}); s['items']['malo'] = {'state': 'ok', 'sha': '0' * 64}; B.save(box / 'series-backdrops.json', s)
        B.bring(d, box); s = B.read(d / 'series-backdrops.json', {})
        self.assertEqual({k: v['state'] for k, v in s['items'].items()}, {'uno': 'ok', 'dos': 'sin-id', 'malo': 'sin-fondo'})
        self.assertTrue(s['dirty']); self.assertFalse(B.due(s['items']['uno'], now + 10 ** 8)); self.assertFalse(B.due(s['items']['dos'], now + 3600)); self.assertTrue(B.due(s['items']['dos'], now + B.WEEK))
        self.assertEqual(B.site(d, s, d / 'site'), 1)
if __name__ == '__main__': unittest.main()
