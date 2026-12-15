import io, json, pathlib, tempfile, unittest, hashlib
import numpy as np
from PIL import Image, ImageDraw
import chapter_images as c, chapter_frames as fr, chapter_match as cm
NOW = 1_797_300_000
def scene(seed=1, w=1280, h=720, sub=False):
    r = np.random.default_rng(seed); im = Image.fromarray(r.integers(40, 215, (18, 32, 3), 'uint8')).resize((w, h), Image.NEAREST)
    if sub:
        d = ImageDraw.Draw(im)
        for i in range(30): x = int(w * .2 + i * w * .02); d.rectangle((x - 2, h * .9 - 2, x + w * .008 + 2, h * .95 + 2), fill=(0, 0, 0)); d.rectangle((x, h * .9, x + w * .008, h * .95), fill=(255, 255, 255))
    return im
def jpg(im): b = io.BytesIO(); im.save(b, 'JPEG', quality=92); return b.getvalue()
def al(titles, eps=12, status='RELEASING'): return {'id': 1, 'episodes': eps, 'status': status, 'startDate': {'year': 2026, 'month': 10, 'day': 5}, 'streamingEpisodes': [{'title': f'Episode {n} - {t}', 'thumbnail': f'https://img1.ak.crunchyroll.com/{t}.jpg'} for n, t in titles]}
def ep(titles): return [[n, 1, t, '2026-10-05' if n == 1 else None, f'https://media.kitsu.app/{n}.jpg'] for n, t in titles]
class T(unittest.TestCase):
    def test_retries(self):
        x = {'seen': NOW}; self.assertTrue(c.due(x, NOW)); x.update(tries=1, last=NOW); self.assertFalse(c.due(x, NOW + 3600)); self.assertTrue(c.due(x, NOW + 6 * 3600))
        x.update(tries=2); self.assertFalse(c.due(x, NOW + 7 * 3600)); self.assertTrue(c.due(x, NOW + 86400)); self.assertFalse(c.due(x, NOW + 15 * 86400)); self.assertFalse(c.due({'seen': NOW, 'source': 'voe'}, NOW))
    def test_list_comes_from_news(self):
        s = c.merge_seen({'items': {}}, {'https://jkanime.net/a/3/': '2026-12-15T09:00:00Z', 'https://jkanime.net/a/1/': '2026-01-01T09:00:00Z', 'https://evil/a/3/': '2026-12-15T09:00:00Z', 'https://jkanime.net/b/2/': 'x'}, c.stamp('2026-12-15T10:00:00Z')); self.assertEqual(list(s['items']), ['https://jkanime.net/a/3/'])
    def test_first_season_list_is_never_used_for_the_second(self):
        first = [(1, 'Operation Strix'), (2, 'Secure a Wife'), (3, 'Prepare for the Interview')]; second = [(1, 'Follow Mama and Papa'), (2, 'Bonds Strategy'), (3, 'Mission and Family')]
        self.assertEqual(cm.oficiales(al(first), {1, 2, 3}, ep(second), True)[0], {}); self.assertEqual(sorted(cm.oficiales(al(first), {1, 2, 3}, ep(first), True)[0]), [1, 2, 3])
    def test_continued_numbering_matches_by_title(self):
        t = [(1, 'Follow Mama and Papa'), (2, 'Bonds Strategy'), (3, 'Mission and Family')]; o = cm.oficiales(al([(n + 12, x) for n, x in t]), {1, 2, 3}, ep(t), True)[0]; self.assertIn('Bonds Strategy', o[2][1])
    def test_frames_skip_subtitles_and_flat(self):
        board = Image.new('RGB', (1279, 719))
        for i in range(9): board.paste((scene(5, 426, 239) if i == 4 else Image.new('RGB', (426, 239), (9, 9, 9))), (i % 3 * 426, i // 3 * 239))
        self.assertIsNotNone(fr.best_frame([(3, board)])); self.assertIsNone(fr.best_frame([(3, Image.new('RGB', (1279, 719), (9, 9, 9)))]))
        self.assertGreaterEqual(fr.subtitles(scene(2, sub=True)), 5); self.assertLess(fr.subtitles(Image.new('RGB', (320, 180), (90, 90, 90))), 5)
    def test_only_public_https(self):
        for u in ('http://voe.sx/e/a', 'https://127.0.0.1/a', 'https://localhost/a', 'https://a.com:81/x', 'file:///etc/passwd'): self.assertIsNone(c.web(u))
        self.assertIsNone(c.fetch('https://example.com/a.jpg'))
    def test_whole_run_and_site(self):
        with tempfile.TemporaryDirectory() as t:
            d = pathlib.Path(t); u = 'https://jkanime.net/serie-x/3/'; (d / 'observations.json').write_text(json.dumps({'newsSeen': {u: '2026-12-15T09:00:00Z'}})); now = c.stamp('2026-12-15T10:00:00Z')
            n = hashlib.sha256(b'https://jkanime.net/serie-x/').hexdigest(); (d / 'series-state').mkdir(); (d / 'series-state' / (n + '.json')).write_text(json.dumps({'episodes': {u: {'providers': [{'url': 'https://streamtape.com/e/abc'}]}}}))
            pages = {'https://streamtape.com/e/abc': b'<img src="https://thumb.tapecontent.net/thumb/ab/cd.jpg">', 'https://thumb.tapecontent.net/thumb/ab/cd.jpg': jpg(scene(3))}
            old = fr.cf.elegir; fr.cf.elegir = lambda im, o=False: (None, {}, '')
            try: s, k = c.work(d, now, get=lambda *a: None, page=pages.get)
            finally: fr.cf.elegir = old
            self.assertEqual((k, s['items'][u]['source'], s['dirty']), (1, 'streamtape', True)); out = d / 'o'; self.assertEqual(c.site(d, s, out), 1)
            j = json.loads((out / 'assets/nuevos.json').read_text()); h = j['series']['serie-x']['3']; self.assertEqual(Image.open(out / f'assets/n/serie-x-3-{h}.webp').size, (320, 180))
class Own(unittest.TestCase):
    def test_own(self):
        import io, json, hashlib, pathlib, tempfile
        from PIL import Image
        b = io.BytesIO(); Image.new('RGB', (640, 360), (200, 80, 40)).save(b, 'JPEG'); raw = b.getvalue(); sha = hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as t:
            d = pathlib.Path(t) / 's'; d.mkdir(); calls = []
            get = lambda k, h: calls.append(k) or (raw if k == 'serie/3' else None)
            want = {'serie/3': sha, 'serie/4': '', 'serie/5': 'a' * 64}
            st, n = c.work(d, 1000, wanted=want, own=get); self.assertEqual(n, 2); self.assertTrue(c.own_changed(st, want))  # la 5 no bajó: se reintenta
            c.site(d, st, pathlib.Path(t) / 'o'); j = json.loads((pathlib.Path(t) / 'o/assets/nuevos.json').read_text())
            self.assertEqual(j['propias']['serie']['4'], ''); self.assertTrue((pathlib.Path(t) / f"o/assets/n/serie-3-{j['propias']['serie']['3']}.webp").exists()); self.assertNotIn('5', j['propias']['serie'])
            st, n = c.work(d, 1001, wanted=None, own=get); self.assertEqual((n, len(st['own'])), (0, 2))  # el editor no responde: nada cambia
            st, n = c.work(d, 1002, wanted={'serie/4': ''}, own=get); self.assertEqual((n, list(st['own'])), (1, ['serie/4'])); self.assertFalse((d / 'chapter-images-own/serie/3.webp').exists())
class Attacks(unittest.TestCase):
    def test_trap_page_is_fast(self):
        import time
        t = time.time(); fr.unpack("}('" * 400_000); fr.unpack("}('" + 'x ' * 100_000 + "',62,1,'" + 'w' * 100_000 + "'.split('|')"); self.assertLess(time.time() - t, 2)
        self.assertEqual(fr.unpack("eval(function(p,a,c,k,e,d){}('0://1.2/3.4',5,5,'https|a|com|x|jpg'.split('|')))"), 'https://a.com/x.jpg')
    def test_images(self):
        from PIL import Image
        def enc(size, kind): b = io.BytesIO(); Image.new('L', size).save(b, kind); return b.getvalue()
        self.assertIsNone(fr.opened(enc((12000, 12000), 'PNG'))); self.assertIsNone(fr.opened(enc((700, 400), 'TIFF'))); self.assertIsNotNone(fr.opened(enc((700, 400), 'PNG')))
    def test_redirects_and_cuts(self):
        import http.client, urllib.request
        q = urllib.request.Request('https://voe.sx/e/a')
        for bad in ('http://voe.sx/', 'https://127.0.0.1/', 'https://localhost/', 'https://[::1]/', 'https://169.254.169.254/latest', 'ftp://a.com/'):
            with self.assertRaises(ValueError, msg=bad): c.Safe().redirect_request(q, None, 302, '', {}, bad)
        self.assertIsNotNone(c.Safe().redirect_request(q, None, 302, '', {}, 'https://otro.com/e/a')); old = c.OPEN
        def cut(*a, **k): raise http.client.IncompleteRead(b'')
        try: c.OPEN = cut; self.assertIsNone(c.web('https://voe.sx/e/a')); self.assertIsNone(c.own_list())
        finally: c.OPEN = old
    def test_box(self):
        from PIL import Image
        b = io.BytesIO(); Image.new('RGB', (320, 180), (9, 99, 199)).save(b, 'WEBP'); good = b.getvalue(); sha = hashlib.sha256(good).hexdigest(); js = b'<script>alert(1)</script>'; u = 'https://jkanime.net/%s/%d/'
        with tempfile.TemporaryDirectory() as t:
            d, x = pathlib.Path(t) / 'd', pathlib.Path(t) / 'x'; d.mkdir(); (x / 'chapter-images/serie').mkdir(parents=True); (x / 'chapter-images/serie/1.webp').write_bytes(good); (x / 'chapter-images/serie/2.webp').write_bytes(js)
            items = {u % ('serie', 1): {'seen': 5, 'tries': 1, 'last': 6, 'source': 'voe', 'sha': sha, 'extra': 'x'}, u % ('serie', 2): {'seen': 5, 'source': 'voe', 'sha': hashlib.sha256(js).hexdigest()}, u % ('serie', 3): {'seen': 5, 'source': 'voe', 'sha': sha}, u % ('../../fuera', 4): {'seen': 5, 'source': 'voe', 'sha': sha}, u % ('serie', 5): {'seen': 5, 'source': 'raro', 'sha': sha}}
            (x / 'chapter-images.json').write_text(json.dumps({'items': items, 'dirty': True, 'published': 3, 'own': {'../../x/1': [sha, sha], 'serie/9': ['', '']}, 'otra': 1})); c.bring(d, x); st = json.loads((d / 'chapter-images.json').read_text())
            self.assertEqual({k for k, v in st['items'].items() if v.get('source')}, {u % ('serie', 1)}); self.assertEqual(st['own'], {'serie/9': ['', '']}); self.assertNotIn('otra', st); self.assertNotIn('extra', st['items'][u % ('serie', 1)])
            self.assertEqual([f.name for f in d.rglob('*') if f.is_file()].count('1.webp'), 1); self.assertFalse((d / 'chapter-images/serie/2.webp').exists()); self.assertEqual(c.site(d, st, pathlib.Path(t) / 'o'), 1)
if __name__ == '__main__': unittest.main()
