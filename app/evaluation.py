"""Small deterministic engineering regression cases; not scientific validation."""
from .brain import candidates
def c(i,text,speaker='A',date='2026-01-01'):
    return {'id':i,'text':text,'speaker':speaker,'event_date':date,'review_status':'unverified','source':'fixture'}
FIXTURES=[
('reverse timeline',[c('1','I left the office at 17:00'),c('2','I arrived home at 16:30')],1,0),
('consistent timeline',[c('1','I left the office at 16:00'),c('2','I arrived home at 17:30')],0,0),
('repeated wording',[c('1','I was there'),c('2','I was there')],0,1),
('explicit negation',[c('1','I was there'),c('2','I was not there')],1,0),
('different speakers',[c('1','I was there'),c('2','I was not there','B')],0,0),
('ambiguous time',[c('1','Niliondoka ofisini saa 5:00'),c('2','Nilifika nyumbani saa 4:30')],0,0),
('Kiswahili denial',[c('1','Nilichukua pesa za duka'),c('2','Sikuchukua pesa za duka')],1,0),
('Kiswahili clock',[c('1','Niliondoka ofisini saa kumi na moja jioni'),c('2','Nilifika nyumbani saa kumi jioni')],1,0),
('unrelated events',[c('1','I read at 17:00'),c('2','I cooked at 16:30')],0,0),
]
def run():
    results=[]
    for name,claims,issues,repeats in FIXTURES:
        r,i=candidates(claims)
        results.append({'name':name,'passed':(len(i),len(r))==(issues,repeats),'expected_conflicts':issues,'actual_conflicts':len(i),'expected_repeats':repeats,'actual_repeats':len(r)})
    return {'scope':'Engineering regression fixtures only; not scientific accuracy','passed':sum(x['passed'] for x in results),'total':len(results),'results':results}


def media_regression():
    import io,wave,struct,math,shutil
    from . import acoustics,vision,media
    out=[]
    if not shutil.which('ffmpeg'):
        return [{'name':'Local decoder','passed':False,'note':'not available'}]
    def check(name,fn):
        try:
            out.append({'name':name,'passed':bool(fn())})
        except Exception:
            out.append({'name':name,'passed':False})
    def voice():
        b=io.BytesIO()
        with wave.open(b,'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(b''.join(struct.pack('<h',int(10000*math.sin(2*math.pi*200*i/8000))) for i in range(8000)))
        x=acoustics.analyse('synthetic.wav',b.getvalue())
        return abs(x['periodic_hz_median']-200)<12 and x['clipped_percent']==0
    def visual():
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'test.mp4'
            media.run(['ffmpeg','-nostdin','-loglevel','error','-f','lavfi','-i','color=blue:s=160x120:r=10','-t','2','-c:v','mpeg4',str(p)],20)
            result=vision.analyse(p.name,p.read_bytes())
            return result['sampled_frames']>=3 and all(f['frame_change_percent']==0 for f in result['frames'][1:])
    check('Synthetic 200 Hz tone',voice)
    check('Synthetic static video',visual)
    for hz in (80,100,120,160,200,250,320,380):
        def tone(hz=hz):
            v=acoustics.periodicity([int(10000*math.sin(2*math.pi*hz*i/8000)) for i in range(640)])
            return v is not None and abs(v-hz)<=hz*.1
        check('Synthetic periodic rate '+str(hz)+' Hz',tone)
    check('Silence: no periodic candidate',lambda:acoustics.periodicity([0]*640) is None)
    return out
