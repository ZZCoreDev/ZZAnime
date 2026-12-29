"""Without network: python3 test_listas.py"""
import unittest,listas as l
DAY='2027-01-20'
def show(i,name,seasons,akas=(),nxt=None,genres=('Action','Anime'),lang='Japanese'):
    return {'id':i,'name':name,'language':lang,'type':'Animation','genres':list(genres),'url':'https://www.tvmaze.com/shows/%d/x'%i,'image':{'medium':'https://static.tvmaze.com/uploads/images/medium_portrait/1/2.jpg'},
            '_embedded':{'akas':[{'name':a} for a in akas],'seasons':[{'number':n,'premiereDate':p,'endDate':e} for n,p,e in seasons],**({'nextepisode':{'airdate':nxt}} if nxt else {})}}
def web(shows,numbers=()):
    calls=[]
    def ask(url,body=None):
        calls.append(url)
        if 'wikidata' in url:return {'results':{'bindings':[{'a':{'value':str(a)},'m':{'value':str(m)}} for a,m in numbers]}}
        if '/search/' in url:return [{'show':s} for s in shows]
        return next(s for s in shows if '/shows/%d?'%s['id'] in url)
    return ask,calls
J='https://jkanime.net/%s/'
def run(shows,airing=(),accepted=None,catalogue=(),before=None,day=DAY,numbers=()):
    ask,calls=web(shows,numbers);return l.build(day,[list(a) for a in airing],accepted or {},catalogue,before,ask,lambda s:None),calls
class T(unittest.TestCase):
    def test_a_season_that_ended_is_over_and_is_not_asked_again(self):
        s=[show(5,'Firefly Wedding',[(1,'2026-10-09','2026-12-25')],['Hotaru no Yomeiri'])];row=[(J%'hotaru','Hotaru no Yomeiri',2026,0)]
        d,_=run(s,row);self.assertEqual(d['ended'],{l.key(J%'hotaru'):DAY});again,calls=run(s,row,before=d,day='2027-04-01');self.assertEqual(again['ended'],d['ended']);self.assertEqual(calls,[])
        back=[show(5,'Firefly Wedding',[(1,'2026-10-09','2026-12-25')],['Hotaru no Yomeiri'],nxt='2027-02-02')];self.assertEqual(run(back,row,before=d,day='2027-01-25')[0]['ended'],{},'it was only resting')
        self.assertEqual(run(s,row,day='2027-01-03')[0]['ended'],{},'a week without a chapter is not the end')
    def test_still_on_the_air(self):
        self.assertEqual(run([show(5,'X Y',[(1,'2026-10-09','2026-12-25')],nxt='2027-02-01')],[(J%'x','X Y',2026,0)])[0]['ended'],{})
        # a series that never stops rests in New Year; one with seasons by year too
        for seasons in ([(2025,'2025-01-04','2025-12-27'),(2026,'2026-01-03','2026-12-20')],[(1,'2026-01-03','2026-12-20')],[(1,'2026-04-03','2026-09-20'),(2,'2026-10-03','2026-12-20')],[(1,'1999-10-20','2000-10-20'),(2026,'2026-04-05','2026-09-27')]):
            self.assertEqual(run([show(5,'Detective Conan',seasons)],[(J%'conan','Detective Conan',2026,0)])[0]['ended'],{},seasons)
        self.assertEqual(run([show(5,'X Y',[])],[(J%'x','X Y',2026,0)])[0]['ended'],{},'without dates nothing is said')
    def test_only_a_sure_match(self):
        end=[(1,'2026-10-09','2026-12-20')]
        for s in (show(5,'One Piece',end,lang='English'),show(5,'Another',end)):self.assertEqual(run([s],[(J%'one-piece','One Piece',2026,0)])[0]['ended'],{})
        self.assertEqual(run([show(5,'X Y',end)],[(J%'x','X Y',2019,0)])[0]['ended'],{},'the season on the air is not ours')
        d,calls=run([show(7,'Blue Box',end)],[(J%'ao','Ao no Hako Season 2',2026,99)],numbers=[(99,7)]);self.assertEqual(len(d['ended']),1);self.assertFalse([c for c in calls if '/search/' in c])
        self.assertEqual(len(run([show(5,'Ao no Hako',end)],[(J%'ao','Ao no Hako 2nd Season',2026,0)])[0]['ended']),1)
    def test_new_series_and_other_names_of_old_ones(self):
        s=[show(5,"Demons' Crest",[(1,'2027-01-06','2027-03-24')],["Devil's Crest",'デモンズ・クレスト'],nxt='2027-01-27',genres=('Action','Anime','Fantasy'))];new={J%'demons-crest':{'title':"Demons' Crest"}}
        r=run(s,accepted=new)[0]['news'];self.assertEqual(len(r),1);r=r[0]
        self.assertEqual((r['slug'],r['genres'],r['status'],r['year'],r['names']),('demons-crest',['accion','fantasia'],'currently',2027,["Devil's Crest"]));self.assertTrue(r['image'] and r['page'])
        long='Kyouran Reijou Nia Liston: Byoujaku Reijou';s=[show(6,'Nia Liston',[(1,'2026-10-06','2027-01-05')],[long,'Kyouran Reijou Nia Liston Byoujaku'])]
        twin={J%'kyouran-reijou-nia-liston':{'title':'Kyouran Reijou Nia Liston'}}
        self.assertEqual(run(s,accepted=twin,catalogue=[(long,2026,J%'nia')])[0]['news'],[],'the same series with a shorter name');self.assertEqual(len(run(s,accepted=twin,catalogue=[(long,2011,J%'nia')])[0]['news']),1)
        self.assertEqual(run(s,accepted={J%'chii-fuyo':{'title':'Chii Fuyo'}})[0]['news'],[],'unknown');self.assertEqual(run([show(6,'X Y Z',[(1,'2027-01-06',None)],genres=('Adult',))],accepted={J%'x':{'title':'X Y Z'}})[0]['news'],[])
    def test_a_new_season_enters_in_its_saga(self):
        s=[show(9,'Bookworm',[(1,'2019-10-03','2019-12-26'),(2,'2020-04-05','2020-06-21'),(4,'2026-04-05','2026-09-20')],['Honzuki no Gekokujou'])];new={J%'honzuki-4':{'title':'Honzuki no Gekokujou 4th Season'}}
        ours=[('Honzuki no Gekokujou 2nd Season',2020,J%'honzuki-2'),('Honzuki no Gekokujou',2019,J%'honzuki'),('Honzuki no Gekokujou',1990,J%'otra'),('Honzuki no Gekokujou Gaiden',2020,J%'gaiden'),('Otra Cosa',2019,J%'cosa')]
        d,_=run(s,accepted=new,catalogue=ours);self.assertEqual(d['news'][0]['saga'],['honzuki','honzuki-2'],'by year; another year or a longer name is not it');self.assertEqual(d['loose'],[])
        d,_=run(s,accepted=new);self.assertEqual((d['news'][0]['saga'],d['loose']),([],['honzuki-4']),'a continuation of something we do not have is left for Robin')
        d,_=run([show(5,'Nueva Obra',[(1,'2027-01-06',None)])],accepted={J%'nueva':{'title':'Nueva Obra'}});self.assertEqual((d['news'][0]['saga'],d['loose']),([],[]))
    def test_failures_keep_what_there_was(self):
        def down(url,body=None):raise OSError('down')
        old={'news':[{'slug':'aa','title':'A'}],'ended':{'k':'2027-01-01'},'shows':{}}
        d=l.build(DAY,[],{J%'aa':{'title':'A'}},[],old,down,lambda s:None);self.assertEqual(d['news'],old['news']);self.assertEqual(d['ended'],old['ended'])
        with self.assertRaises(SystemExit):l.build(DAY,[[J%str(i),'T %d'%i,2026,0] for i in range(9)],{},[],None,down,lambda s:None)
if __name__=='__main__':unittest.main()
