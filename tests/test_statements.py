"""Kiswahili and English clarification rules: what must be found, and what must be left alone."""
import unittest
from app import statements as T
def found(a,b,speakers=('A','A'),dates=('','')):
    r=T.conflicts([{'id':'1','text':a,'speaker':speakers[0],'event_date':dates[0]},{'id':'2','text':b,'speaker':speakers[1],'event_date':dates[1]}])
    return r[0]['type'] if r else None
class Statements(unittest.TestCase):
 def test_clock(self):
    for text,want in {'saa moja asubuhi':'07:00','saa 2 usiku':'20:00','saa kumi na moja jioni':'17:00','saa 11:00 jioni':'17:00','saa kumi na mbili jioni':'18:00','saa kumi na mbili asubuhi':'06:00','saa sita mchana':'12:00','saa sita usiku':'00:00','saa nane na nusu mchana':'14:30','saa tatu kasoro robo asubuhi':'08:45','saa nne na dakika kumi asubuhi':'10:10','saa kumi alfajiri':'04:00','saa saba usiku':'01:00','saa 17:00':'17:00','at 5 pm':'17:00','17:30':'17:30'}.items():
        self.assertEqual(T.spell(T.clock(text)),want,text)
    for text in ('saa tatu','saa ngapi','5:00','sina saa','saa 25:00'):
        self.assertIsNone(T.clock(text),text)
 def test_numbers(self):
    for text,want in {'milioni mbili na laki tano':2500000,'laki tano':500000,'elfu hamsini':50000,'milioni moja na nusu':1500000,'ishirini na tano':25,'2 milioni':2000000}.items():
        self.assertEqual(T.number(text.split())[0],want,text)
 def test_found(self):
    for a,b,kind in [
     ('Nilichukua pesa','Sikuchukua pesa','explicit_negation'),
     ('Nilikuwa ofisini','Sikuwa ofisini','explicit_negation'),
     ('Namfahamu Juma','Simfahamu Juma','explicit_negation'),
     ('Ninajua nani alichukua mzigo','Sijui nani alichukua mzigo','explicit_negation'),
     ('Nilikwenda dukani jana','Sikwenda dukani','explicit_negation'),
     ('Hapana. Sikuchukua pesa za duka.','Nilichukua pesa za duka kulipa mzigo.','explicit_negation'),
     ('Baraka alichukua funguo','Baraka hakuchukua funguo','explicit_negation'),
     ('I was there',"I wasn't there",'explicit_negation'),
     ('I took the money',"I didn't take the money",'explicit_negation'),
     ('Niliondoka ofisini 17:00','Nilifika nyumbani 16:30','timeline_candidate'),
     ('Niliondoka kazini saa kumi na moja jioni','Nilifika nyumbani saa kumi jioni','timeline_candidate'),
     ('Nilifika ofisini saa mbili asubuhi','Nilifika ofisini saa nne asubuhi','time_differs'),
     ('Nilimuona Juma dukani jana','Nilimuona Juma dukani juzi','day_differs'),
     ('Nilichukua milioni 2','Nilichukua milioni 5','amount_differs'),
     ('Nilipokea shilingi 50,000 kutoka kwa Juma','Nilipokea laki moja kutoka kwa Juma','amount_differs'),
     ('Walikuja watu watatu dukani','Walikuja watu wanne dukani','amount_differs'),
     ('Jana usiku nilikuwa nyumbani','Jana usiku nilikuwa dukani','place_differs'),
     ('Nilikuwa peke yangu','Nilikuwa na Baraka dukani','company_differs')]:
        self.assertEqual(found(a,b),kind,a+' / '+b)
        self.assertEqual(found(b,a),kind,'reversed: '+a+' / '+b)
 def test_left_alone(self):
    for a,b in [
     ('Nilichukua pesa','Sikuchukua funguo'),
     ('Nilikuwa ofisini asubuhi','Nilikuwa nyumbani jioni'),
     ('Niliondoka ofisini saa kumi jioni','Nilifika nyumbani saa kumi na moja jioni'),
     ('Niliondoka ofisini saa 5:00','Nilifika nyumbani saa 4:30'),
     ('Nilimuona Juma jana','Nilimuona Asha juzi'),
     ('Nilichukua milioni 2','Nilirudisha milioni 1'),
     ('Siku ile nilikuwa dukani','Simu yangu ilikuwa nyumbani'),
     ('Juma alichukua pesa','Asha hakuchukua pesa'),
     ('Sikuwa dukani','Nilikuwa nyumbani'),
     ('Nilifunga duka saa mbili usiku','Nilifungua duka saa mbili asubuhi'),
     ('Hapa kuna watu','Hakika nilifika'),
     ('Nilikuwa peke yangu asubuhi','Nilikuwa na Baraka jioni'),
     ('I read at 17:00','I cooked at 16:30')]:
        self.assertIsNone(found(a,b),a+' / '+b)
 def test_speakers_and_dates(self):
    self.assertIsNone(found('Nilikuwa dukani','Sikuwa dukani',('Asha','Juma')))
    self.assertEqual(found('Baraka alichukua pesa','Baraka hakuchukua pesa',('Asha','Juma')),'explicit_negation')
    self.assertIsNone(found('Nilikuwa dukani','Sikuwa dukani',dates=('2026-12-01','2026-12-02')))
 def test_inside_one_answer(self):
    r=T.conflicts([{'id':'1','text':'Niliondoka ofisini saa kumi na moja jioni. Nilifika nyumbani saa kumi jioni.','speaker':'','event_date':''}])
    self.assertEqual((r[0]['type'],r[0]['claim_ids']),('timeline_candidate',['1']))
    self.assertIn('17:00 / 16:00',r[0]['finding_sw'])
 def test_words_just_heard(self):
    earlier=['Niliondoka ofisini saa kumi na moja jioni.']
    self.assertEqual([x['type'] for x in T.against('Nilifika nyumbani saa kumi jioni',earlier,[])],['timeline_candidate'])
    for harmless in ('Uliondoka ofisini saa kumi?','Ulifika nyumbani saa kumi jioni','Nilifika nyumbani saa moja usiku.','Sijui.'):
        self.assertEqual(T.against(harmless,earlier,[]),[],harmless)
    saved=[{'id':'c1','text':'Sikuchukua pesa za duka.','speaker':'Asha','event_date':''}]
    self.assertEqual(T.against('Nilichukua pesa za duka.',[],saved)[0]['claim_ids'],['heard-0','c1'])
if __name__=='__main__':
    unittest.main()
