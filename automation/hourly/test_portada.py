import datetime, json, os, pathlib, tempfile, unittest
import portada as p
J = lambda s: 'https://jkanime.net/%s/' % s
F = 'https://zzanime-editor.zzcoredev.workers.dev/title/11111111-1111-4111-8111-111111111111/'
KNOWN = {J(c) for c in 'abcdefghijklmnop'}
def pick(feed='', airing='', told=None, racy=(), past=None, no='', day='2027-01-05'):
    urls = p.choose(day, [J(c) for c in feed], [J(c) for c in airing], told or {}, KNOWN, {p.mark(J(c))[:16] for c in racy}, past or {}, lambda u: u not in {J(c) for c in no})
    return ''.join('F' if u == F else u.split('/')[3] for u in urls)
class Portada(unittest.TestCase):
    def test_newest_first_and_six(self):
        self.assertEqual(pick('abcdefgh'), 'abcdef')
    def test_two_of_the_most_watched_go_first(self):
        self.assertEqual(pick('abcdef', told={'watched': [F, J('m'), J('n')]}), 'Fmabcd')
    def test_what_robin_pinned_or_hid_is_not_repeated(self):
        self.assertEqual(pick('abcdefgh', told={'pinned': [J('a')], 'hidden': [J('c')]}), 'bdefgh')
    def test_no_wide_picture_unknown_or_racy_never_enter(self):
        self.assertEqual(pick('abzcdefgh', no='a', racy='b'), 'cdefgh')
    def test_the_ones_of_these_days_wait_and_come_back_when_there_is_nothing_else(self):
        past = {'2027-01-04': [J(c) for c in 'abc']}
        self.assertEqual(pick('abcdefghi', past=past), 'defghi')
        self.assertEqual(sorted(pick('abcde', past=past)), list('abcde'))
    def test_airing_fills_the_rest_and_changes_every_day(self):
        self.assertTrue(pick('ab', 'cdefghij').startswith('ab'))
        self.assertGreater(len({pick('ab', 'cdefghij', day='2027-01-%02d' % d) for d in range(1, 9)}), 4)
    def run_day(self, folder, ask, day=5):
        os.environ['ZZ_EDITOR_CLOUD_KEY'] = 'x'
        return p.main(folder, datetime.datetime(2027, 1, day, tzinfo=datetime.timezone.utc), ask, lambda u: True, lambda: [])
    def test_once_a_day_and_the_state_keeps_three(self):
        with tempfile.TemporaryDirectory() as d:
            sent = []
            ask = lambda key, body=None: sent.append(body) or {}
            for day in (5, 5, 6, 7, 8):
                self.run_day(d, ask, day)
            self.assertEqual([b['day'][-1] for b in sent if b], ['5', '6', '7', '8'])
            self.assertEqual(sorted(json.loads((pathlib.Path(d) / 'home-picks.json').read_text())), ['2027-01-06', '2027-01-07', '2027-01-08'])
            picks = [u for b in sent if b for u in b['items']]
            self.assertEqual((len(picks), len(set(picks))), (24, 24), 'four days without repeating')
    def test_a_failure_is_tried_again(self):
        with tempfile.TemporaryDirectory() as d:
            def ask(key, body=None):
                raise OSError()
            self.assertEqual(self.run_day(d, ask), 0)
            self.assertFalse((pathlib.Path(d) / 'home-picks.json').exists())
if __name__ == '__main__':
    unittest.main()
