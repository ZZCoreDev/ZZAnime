"""Without network: python3 test_premieres.py"""
import unittest
import premieres as P

def show(i,**o):return {'id':i,'name':'Show %d'%i,'genres':['Action','Anime'],'language':'Japanese','premiered':'2026-10-01','image':{'medium':'https://static.tvmaze.com/uploads/images/medium_portrait/1/%d.jpg'%i},'url':'https://www.tvmaze.com/shows/%d/show-%d'%(i,i),**o}
def chapter(s,date,number=1,season=1,**o):return {'airdate':date,'number':number,'season':season,'type':'regular','airtime':'23:00','airstamp':date+'T14:00:00+00:00','_embedded':{'show':s},**o}

class Test(unittest.TestCase):
    def test_choose(self):
        a=show(1);c=[chapter(a,'2027-01-08',2),chapter(a,'2027-01-01',1),chapter(show(2,language='Chinese'),'2027-01-01'),chapter(show(3,genres=['Drama']),'2027-01-01'),chapter(show(4,genres=['Anime','Adult']),'2027-01-01'),
           chapter(show(5),'2026-12-01'),chapter(show(6),'2029-01-01'),chapter(show(7),'2027-01-01',None),chapter(show(8),'2027-01-01',type='insignificant_special'),chapter(show(9),''),{'airdate':'2027-01-01'}]
        got=P.choose(c,'2026-12-28');self.assertEqual(list(got),[1]);self.assertEqual(got[1][0]['number'],1)
    def test_row(self):
        s=show(1,name='Marriage Toxin');r=P.row(chapter(s,'2027-01-05',1,2),s,[{'name':'Marriagetoxin'},{'name':'marriage  toxin'},{'name':'結婚'}],[{'number':1,'premiereDate':'2026-04-07'},{'number':2,'premiereDate':'2027-01-05'}],{9,3})
        self.assertEqual(r['names'],['Marriage Toxin','Marriagetoxin']);self.assertEqual((r['season'],r['year'],r['first'],r['anilist'],r['genres']),(2,2027,True,[3,9],['Acción']));self.assertEqual(r['at'],1799157600)
    def test_year_of_the_season(self):
        s=show(1,premiered='2015-10-06');self.assertEqual(P.row(chapter(s,'2027-01-09',13,3),s,[],[{'number':3,'premiereDate':'2025-10-12'}],())['year'],2025)
        self.assertEqual(P.row(chapter(s,'2027-01-09',13,3),s,[],[],())['year'],0,'unknown is not invented');self.assertEqual(P.row(chapter(s,'2027-01-09',1,2027),s,[],[],())['season'],0)
    def test_foreign_addresses(self):
        s=show(1,image={'medium':'https://bad.invalid/a.jpg'},url='javascript:1');r=P.row(chapter(s,'2027-01-09',airtime=''),s,[],[],());self.assertEqual((r['image'],r['page']),('',''));self.assertNotIn('at',r)
    def test_build(self):
        c=[chapter(show(i),'2027-01-%02d'%(i%28+1)) for i in range(1,21)]
        def ask(url,body=None):
            if 'schedule' in url:return c
            if 'wikidata' in url:raise OSError('down')
            return {'_embedded':{'akas':[],'seasons':[]}}
        d=P.build('2026-12-28',ask,lambda s:None);self.assertEqual(len(d['shows']),20);self.assertEqual([d['source'],d['license']],['TVmaze','CC BY-SA 4.0'])
        self.assertEqual([r['date'] for r in d['shows']],sorted(r['date'] for r in d['shows']));c[:]=c[:5]
        with self.assertRaises(SystemExit):P.build('2026-12-28',ask,lambda s:None)
if __name__=='__main__':unittest.main()
