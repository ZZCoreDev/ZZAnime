"""Pruebas sin red de ficha_backdrops.py (y, si hay Pillow, de la parte de fichas de series_backdrops.py)."""
import io, json, pathlib, tempfile, unittest, uuid
import ficha_backdrops as F, series_backdrops as B
try: from PIL import Image
except ImportError: Image = None
ID = lambda n: str(uuid.UUID(int=n)); NOW = 1_800_000_000; OWN = 'https://editor.zzanime.uk/api/wide/' + ID(1) + '/' + 'a' * 64
def item(n, title='Una', **b): return {'id': ID(n), 'body': {'title': title, 'kind': 'movie', **b}}
MANY = [item(n, 'Vieja %d' % n) for n in range(1000, 1120)]
class Box(unittest.TestCase):
    def setUp(self): self.d = pathlib.Path(tempfile.mkdtemp()); self.asked = []
    def go(self, rows, now=NOW, **k):
        k = {'get': lambda key: MANY + rows, 'wide': lambda key: key >= 'ed-' + ID(1000), 'known': lambda a: self.asked.append(a) or {}, 'scenes': lambda *a: [], **k}
        return F.main(self.d, now, 'llave', 'fan', **k)
    def state(self): return B.read(self.d / 'series-backdrops.json', {})
    def todo(self): return B.read(self.d / 'ficha-candidates.json', [])
    def test_only_the_new_ones_without_picture(self):
        self.assertIn('1 por buscar', self.go([item(1, 'Nueva', year=2020, aliases=['New', 'capitulo-0:x'])]))
        self.assertEqual([c[0] for c in self.todo()], ['ed-' + ID(1)]); self.assertEqual(self.todo()[0][3]['names'], ['New'])
        self.assertEqual({x['state'] for x in self.state()['items'].values()}, {'ya'}); self.assertEqual(len(self.state()['items']), 120)
        self.assertEqual(self.go([], NOW + 60), 'no toca')
    def test_nothing_is_read_when_there_is_nothing_new(self):
        self.go([]); self.assertEqual(self.go([], NOW + 3600, get=lambda k: self.fail('no debía leer')), 'sin novedades')
        B.save(self.d / 'discord-fichas.json', {'known': [ID(1)]}); self.assertIn('1 por buscar', self.go([item(1)], NOW + 3600))
    def test_unknown_answer_or_short_list_changes_nothing(self):
        self.go([item(1)], wide=lambda k: None); self.assertEqual((self.todo(), self.state()['items']), ([], {}))
        self.assertEqual(self.go([], NOW + 9999, get=lambda k: [item(2)]), 'sin catálogo'); self.assertEqual(F.main(self.d, NOW, ''), 'no toca')
    def test_no_more_than_a_few_each_time(self):
        self.go([item(n) for n in range(1, 30)]); self.assertEqual(len(self.todo()), F.PER_RUN)
    def test_own_picture_and_episode_zero_need_no_search(self):
        self.go([item(1, bannerUrl=OWN), item(2, aliases=['capitulo-0:kaiju'])]); self.assertEqual(self.asked, [])
        a, b = self.todo(); self.assertEqual((a[3]['own'], b[3]['copy']), (OWN, 'https://fondos.zzanime.uk/f/kaiju.webp'))
        self.assertEqual(F.row(item(1, bannerUrl='https://malo.example/a.jpg'))['own'], ''); self.assertIsNone(F.row(item(1, 'a\nb'))); self.assertIsNone(F.row({'id': '../x', 'body': {}}))
    def test_a_later_own_picture_replaces_the_found_one(self):
        self.go([]); s = self.state(); s['items']['ed-' + ID(1)] = {'state': 'ok', 'sha': 'b' * 64, 'src': B.mark(''), 'last': NOW}; s['fichasAll'] = 0; B.save(self.d / 'series-backdrops.json', s)
        self.go([item(1)], NOW + 7200); self.assertEqual(self.todo(), []); s = self.state(); s['fichasAll'] = 0; B.save(self.d / 'series-backdrops.json', s)
        self.go([item(1, bannerUrl=OWN)], NOW + 9999); self.assertEqual(len(self.todo()), 1)
    def test_a_removed_ficha_takes_its_picture_away(self):
        self.go([]); s = self.state(); s['items']['ed-' + ID(1)] = {'state': 'ok'}; s['items']['serie'] = {'state': 'ok'}; s['fichasAll'] = 0; B.save(self.d / 'series-backdrops.json', s)
        self.go([], NOW + 9999); s = self.state(); self.assertNotIn('ed-' + ID(1), s['items']); self.assertIn('serie', s['items']); self.assertTrue(s['dirty'])
    def test_recognise_needs_one_single_number(self):
        say = lambda *v: [{'mainsnak': {'datavalue': {'value': x}}} for x in v]
        look = lambda rows: {'a': ({'q': 'Q1'}, []), 'b': (None, [{'q': 'Q2'}])}
        ids = F.recognise([{}], look, lambda q, *a: {'Q1': {'claims': {'P345': say('tt0123456'), 'P4947': say('5', '6'), 'P8729': say('77'), 'P4835': say('x')}}})
        self.assertEqual(ids, {'a': {'al': '77', 'imdb': 'tt0123456', 'tmdb': '', 'tvdb': ''}})
        r = F.row(item(1)); got = []; c = F.candidate(r, {ID(1): ids['a']}, 'k', lambda *a: got.append(a) or ['u']); self.assertEqual((got, c[3]['al'], c[3]['fan']), ([('movies', 'tt0123456', 'k')], 77, ['u']))
        self.assertEqual(F.candidate(r, {}, 'k', lambda *a: self.fail())[3]['fan'], [])
    def test_wikidata_resting_does_not_stop_it(self):
        def rest(a): raise F.F.Rest('429')
        self.assertIn('1 por buscar', self.go([item(1)], known=rest)); self.assertEqual(len(self.todo()), 1)
@unittest.skipUnless(Image, 'sin Pillow')
class Pictures(unittest.TestCase):
    FAN = 'https://assets.fanart.tv/fanart/movies/1/moviebackground/a.jpg'
    def jpg(self, w, h, plain=False):
        im = Image.new('RGB', (w, h), (90, 40, 20)); o = io.BytesIO()
        if not plain: im.paste((250, 240, 200), (w // 2, 0, w, h))
        im.save(o, 'JPEG'); return o.getvalue()
    def net(self, media=(), **files):
        def get(u, data=None): return json.dumps({'data': {'Page': {'media': list(media)}, 'Media': media[0] if media else None}}).encode() if data else files.get('fan') if u == self.FAN else files.get('own') if u == OWN else None
        return get
    def media(self, fmt='MOVIE', **k): return {'id': 5, 'format': fmt, 'isAdult': False, 'genres': [], 'tags': [], 'title': {'romaji': 'Una'}, 'synonyms': [], 'startDate': {'year': 2020}, **k}
    def test_order_and_limits(self):
        x = {'kind': 'movie', 'fan': [self.FAN]}; f = lambda x, g: B.ficha('ed-1', 'Una', 2020, x, g)
        st, b = f(x, self.net(fan=self.jpg(1920, 1080))); self.assertEqual((st, Image.open(io.BytesIO(b)).size), ('ok', (1600, 900)))
        self.assertEqual(f({**x, 'own': OWN}, self.net(own=self.jpg(1200, 500), fan=self.jpg(1920, 1080)))[1][:4], b'RIFF')
        for bad in (self.jpg(1000, 562), self.jpg(1920, 1080, True), self.jpg(1080, 1920), b'x', None): self.assertEqual(f(x, self.net(fan=bad)), ('sin-fondo', None))
        self.assertEqual(f({'kind': 'movie'}, self.net()), ('sin-id', None))
        self.assertEqual(f(x, self.net([self.media(isAdult=True)], fan=self.jpg(1920, 1080))), ('delicada', None))
        self.assertEqual(f({'kind': 'movie'}, self.net([self.media('TV')]))[0], 'sin-id'); self.assertEqual(f({'kind': 'movie'}, self.net([self.media()]))[0], 'sin-fondo')
        self.assertIsNone(B.fetch('https://assets.fanart.tv.malo.example/fanart/a.jpg')); self.assertIsNone(B.fetch('http://assets.fanart.tv/fanart/a.jpg'))
    def test_round_trip(self):
        d, box = pathlib.Path(tempfile.mkdtemp()), pathlib.Path(tempfile.mkdtemp()); key = 'ed-' + ID(1)
        B.save(d / 'series-backdrops.json', {'items': {'ed-' + ID(2): {'state': 'ya'}}, 'fichas': 7, 'fichasAll': 8}); B.save(d / 'ficha-candidates.json', [[key, 'Una', None, {'kind': 'movie', 'own': OWN}]])
        B.export(d, box, NOW); B.save(box / 'candidates.json', [c for c in B.read(box / 'candidates.json', []) if len(c) == 4])  # sin las series de verdad
        B.work(box, NOW, self.net(own=self.jpg(1920, 1080))); B.bring(d, box); s = B.read(d / 'series-backdrops.json', {})
        self.assertEqual((s['items'][key]['state'], s['items'][key]['src'], s['items']['ed-' + ID(2)]['state'], s['fichas'], s['fichasAll'], s['dirty']), ('ok', B.mark(OWN), 'ya', 7, 8, True))
        self.assertFalse((d / 'ficha-candidates.json').exists()); self.assertEqual(B.site(d, s, d / 'site'), 1); self.assertTrue((d / 'site/assets/f' / (key + '.webp')).exists())
        # Otra búsqueda que no encuentra nada no quita la que ya había.
        B.save(d / 'ficha-candidates.json', [[key, 'Una', None, {'kind': 'movie'}]]); B.export(d, box, NOW); B.save(box / 'candidates.json', B.read(box / 'candidates.json', [])[-1:]); B.work(box, NOW, self.net()); B.bring(d, box)
        self.assertEqual(B.read(d / 'series-backdrops.json', {})['items'][key]['state'], 'ok')
if __name__ == '__main__': unittest.main()
