"""27/12/2026 (Robin): toda tarea con llaves corre solo desde main, y toda acción de fuera va fijada por su huella."""
import re,unittest
from pathlib import Path
FLOWS=sorted((Path(__file__).resolve().parents[2]/'.github/workflows').glob('*.yml'))
def jobs(text):
    body=re.split(r'(?m)^jobs:[ \t]*\n',text)[1]
    parts=re.split(r'(?m)^  ([A-Za-z0-9_-]+):[ \t]*\n',body)
    return dict(zip(parts[1::2],parts[2::2]))
class Keys(unittest.TestCase):
    def test_jobs_with_keys_only_on_main(self):
        seen=0
        for f in FLOWS:
            text=f.read_text(encoding='utf-8').replace('\r\n','\n')
            self.assertNotIn('secrets.',text.split('\njobs:')[0],f.name)
            self.assertNotRegex(text,r'(?m)^\s*secrets:\s*inherit',f.name)
            for name,body in jobs(text).items():
                if 'secrets.' not in body:continue
                seen+=1;guard=re.search(r'(?m)^    if: (.+)$',body)
                self.assertTrue(guard and "github.ref == 'refs/heads/main'" in guard[1] and "github.repository == 'ZZCoreDev/ZZAnime'" in guard[1],f.name+' '+name)
        self.assertGreaterEqual(seen,13)
    def test_no_dangerous_trigger_and_actions_pinned(self):
        for f in FLOWS:
            text=f.read_text(encoding='utf-8')
            self.assertNotIn('pull_request_target',text,f.name)
            for use in re.findall(r'(?m)^\s*(?:- )?uses:\s*(\S+)',text):
                self.assertRegex(use,r'^(\./|[\w.-]+/[\w./-]+@[0-9a-f]{40}$)',f.name)
if __name__=='__main__':unittest.main()
