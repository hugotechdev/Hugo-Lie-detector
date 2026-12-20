"""Small deterministic engineering regression cases; not scientific validation."""
from .brain import candidates
def c(i,text,speaker='A',date='2026-01-01'):return {'id':i,'text':text,'speaker':speaker,'event_date':date,'review_status':'unverified','source':'fixture'}
FIXTURES=[
('reverse timeline',[c('1','I left the office at 17:00'),c('2','I arrived home at 16:30')],1,0),
('consistent timeline',[c('1','I left the office at 16:00'),c('2','I arrived home at 17:30')],0,0),
('repeated wording',[c('1','I was there'),c('2','I was there')],0,1),
('explicit negation',[c('1','I was there'),c('2','I was not there')],1,0),
('different speakers',[c('1','I was there'),c('2','I was not there','B')],0,0),
('ambiguous time',[c('1','Niliondoka ofisini saa 5:00'),c('2','Nilifika nyumbani saa 4:30')],0,0),
('unrelated events',[c('1','I read at 17:00'),c('2','I cooked at 16:30')],0,0),
]
def run():
    results=[]
    for name,claims,issues,repeats in FIXTURES:
        r,i=candidates(claims);results.append({'name':name,'passed':(len(i),len(r))==(issues,repeats),'expected_conflicts':issues,'actual_conflicts':len(i),'expected_repeats':repeats,'actual_repeats':len(r)})
    return {'scope':'Engineering regression fixtures only; not scientific accuracy','passed':sum(x['passed'] for x in results),'total':len(results),'results':results}
