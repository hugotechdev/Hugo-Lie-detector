"""Turns the sound of an interview into a conversation: who spoke, when, and what was said.

The recording stays on the device that made it. The device sends the sound in pieces of about a minute. Each piece
waits in memory, is worked on in a temporary folder and is then gone; only the words and the measurements remain.
Work already done is kept, so when something fails the device sends that piece again and only the gaps are filled.
"""
import io, json, queue, tempfile, threading, wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from . import acoustics, speakers, speech, storage as S

MAX_WAITING=300       # pieces held in memory at one time, for all customers
SAME_VOICE=.45        # when nobody introduced themselves: similar enough to be the same voice as before
_jobs=queue.Queue()
_worker=None
_start=threading.Lock()

def consent(d,case_id,scope):
    r=d.one('SELECT granted FROM consents WHERE case_id=? AND scope=? ORDER BY created_at DESC,id DESC LIMIT 1',(case_id,scope))
    return bool(r and r['granted'])
def set_state(clip_id,state,note=''):
    with S.db() as d:
        d.run('UPDATE clips SET state=?,note=? WHERE id=?',(state,note[:300],clip_id))
def recover():
    """Pieces that were waiting in memory are gone after a restart. The device sends them again."""
    with S.db() as d:
        d.run("UPDATE clips SET state='needed',note='' WHERE state='waiting'")
def busy():
    return _jobs.qsize()>=MAX_WAITING
def enqueue(clip_id,suffix='',data=None):
    """`data` is the sound itself. Without it the piece is one stored on the server by an earlier version."""
    global _worker
    _jobs.put((clip_id,suffix,data))
    with _start:
        if _worker is None or not _worker.is_alive():
            _worker=threading.Thread(target=work,daemon=True,name='transcripts')
            _worker.start()
def work():
    while True:
        clip_id,suffix,data=_jobs.get()
        try:
            process(clip_id,suffix,data)
        except ValueError as e:
            set_state(clip_id,'failed',str(e))
        except Exception:
            set_state(clip_id,'failed','Processing stopped. Try again. / Kazi imesimama. Jaribu tena.')
        finally:
            data=None
            _jobs.task_done()

def stored(evidence_id):
    with S.db() as d:
        e=d.one('SELECT filename,raw,sha256 FROM tia_evidence WHERE id=?',(evidence_id,))
    data=S.decrypt_bytes(e['raw']) if e else b''
    if not data or S.digest(data)!=e['sha256']:
        raise ValueError('A recording failed its integrity check / Rekodi moja haikupita ukaguzi')
    return Path(e['filename']).suffix.lower(),data
def pack(vector):
    return S.encrypt(np.asarray(vector,dtype='<f4').tobytes())
def unpack(sealed):
    return np.frombuffer(S.decrypt_bytes(sealed),dtype='<f4')
def wav(samples_):
    out=io.BytesIO()
    with wave.open(out,'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(speakers.RATE)
        w.writeframes((np.clip(samples_,-1,1)*32767).astype('<i2').tobytes())
    return out.getvalue()

def process(clip_id,suffix,data):
    with S.db() as d:
        clip=d.one('SELECT * FROM clips WHERE id=?',(clip_id,))
        inv=clip and S.unseal('interviews',d.one('SELECT * FROM interviews WHERE id=?',(clip['interview_id'],)))
        if not inv or inv['transcript_state']=='confirmed':
            return
        if not consent(d,inv['case_id'],'media'):
            raise ValueError('Recording consent required / Ridhaa ya kurekodi inahitajika')
        people=S.unseal('participants',d.all('SELECT * FROM participants WHERE interview_id=? ORDER BY created_at,id',(inv['id'],)))
        separated=clip['separated'] or clip['role']=='baseline'
    if data is None:
        suffix,data=stored(clip['evidence_id'])
    failed=0
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/('sound'+suffix)
        path.write_bytes(data)
        if not clip['features']:
            measure(clip_id,path.name,data)
        if not separated:
            separate(clip,people,path)
        if clip['role']!='baseline':
            failed=write_text(clip,inv,people,path)
    if failed:
        set_state(clip_id,'failed',f'{failed} parts were not written. Continue to retry. / Sehemu {failed} hazijaandikwa. Bonyeza endelea.')
    else:
        set_state(clip_id,'done')
def measure(clip_id,name,data):
    """Loudness and pitch, for comparing this piece with the reference sample."""
    try:
        f=acoustics.analyse(name,data)
    except ValueError:
        return
    keep={'rms_dbfs':f['rms_dbfs'],'periodic_hz':f['periodic_hz_median'],'decoded_seconds':f['decoded_seconds']}
    with S.db() as d:
        d.run('UPDATE clips SET features=? WHERE id=?',(S.encrypt(json.dumps(keep)),clip_id))
def separate(clip,people,path):
    if not speakers.ready():
        raise ValueError('Speaker separation is not installed on this server / Kutenganisha wasemaji hakujawekwa kwenye server')
    known={p['id']:unpack(p['voiceprint']) for p in people if p['voiceprint']}
    items=[{**x,'clip':clip['id']} for x in speakers.pieces(path)]
    speakers.assign(items,known)
    turns=speakers.turns(items)
    for t in turns:
        own=[x['voice'] for x in items if x['voice'] is not None and x['key']==t['key'] and x['start']>=t['start'] and x['end']<=t['end']]
        t['voice']=np.mean(own,axis=0) if own else None
    with S.db() as d:
        if not known:
            same_voices(d,clip['interview_id'],turns,len(people) if len(people)>1 else None)
        d.run('DELETE FROM spoken WHERE clip_id=?',(clip['id'],))
        for t in turns:
            key=t['key']
            d.run('INSERT INTO spoken(id,interview_id,clip_id,start_s,end_s,voice_key,participant_id,sure,voice,text,text_state,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(S.uid(),clip['interview_id'],clip['id'],round(t['start'],2),round(t['end'],2),key,key[2:] if key.startswith('p:') else t.get('participant'),int(t['sure']),pack(t['voice']) if t['voice'] is not None and not known else '','','pending',S.now()))
        d.run('UPDATE clips SET separated=1 WHERE id=?',(clip['id'],))
def same_voices(d,interview_id,turns,count):
    """Give voices in this piece the names they had in earlier pieces. `count` is how many people take part."""
    unit=lambda v:v/max(float(np.linalg.norm(v)),1e-9)
    earlier={}
    person={}
    for r in d.all("SELECT voice_key,participant_id,voice FROM spoken WHERE interview_id=? AND voice<>''",(interview_id,)):
        earlier.setdefault(r['voice_key'],[]).append(unpack(r['voice']))
        person[r['voice_key']]=r['participant_id']
    centres={k:unit(np.mean(v,axis=0)) for k,v in earlier.items()}
    here={}
    for t in turns:
        if t['voice'] is not None:
            here.setdefault(t['key'],[]).append(t['voice'])
    # The voice heard most is placed first, so a cough or a passer-by does not take a participant's place.
    renamed={}
    for key,found in sorted(here.items(),key=lambda x:-len(x[1])):
        v=unit(np.mean(found,axis=0))
        near=max(centres,key=lambda k:float(centres[k]@v),default=None)
        if near is None or float(centres[near]@v)<SAME_VOICE and not (count and len(centres)>=count):
            near=f"v:{max([int(k[2:]) for k in centres],default=0)+1}"
            centres[near]=v
        renamed[key]=near
    for t in turns:
        t['key']=renamed.get(t['key'],next(iter(renamed.values()),'v:1'))
        t['participant']=person.get(t['key'])
def write_text(clip,inv,people,path):
    """Send each turn to the provider, only with consent. Returns how many turns could not be written."""
    with S.db() as d:
        if not speech.configured() or not consent(d,inv['case_id'],'external_ai'):
            return 0
        rows=d.all("SELECT id,start_s,end_s FROM spoken WHERE clip_id=? AND text_state IN ('pending','failed') ORDER BY start_s",(clip['id'],))
    if not rows:
        return 0
    names=[p['name'] for p in people]
    context='Interview in Kiswahili, sometimes mixed with English. '+(inv.get('objective') or '')
    audio=speakers.decode(path)
    failed=0
    def one(r):
        a,b=max(0,int((r['start_s']-.15)*speakers.RATE)),int((r['end_s']+.2)*speakers.RATE)
        try:
            return r['id'],speech.transcribe(wav(audio[a:b]),context=context,terms=names),'done'
        except speech.SpeechError:
            return r['id'],'','failed'
    with ThreadPoolExecutor(4) as pool:
        for i,text,state in pool.map(one,rows):
            failed+=state=='failed'
            with S.db() as d:
                d.run('UPDATE spoken SET text=?,text_state=? WHERE id=? AND edited=0',(S.encrypt(text) if text else '',state,i))
    return failed

def conversation(d,interview_id):
    rows=S.unseal('spoken',d.all('SELECT s.id,s.clip_id,c.at_seconds AS clip_at,c.evidence_id,s.start_s,s.end_s,s.voice_key,s.participant_id,s.sure,s.text,s.text_state,s.edited,s.claim_id FROM spoken s JOIN clips c ON c.id=s.clip_id WHERE s.interview_id=? ORDER BY c.at_seconds,s.start_s,s.id',(interview_id,)))
    return [r for r in rows if r['text'] or r['text_state']!='done']
def exchanges(rows,interviewee):
    """Pair what interviewers asked with the interviewee's whole answer."""
    out=[]
    question,answer,ids=[],[],[]
    for r in rows:
        if not r['text']:
            continue
        if r['participant_id']==interviewee:
            answer.append(r['text'])
            ids.append(r['id'])
        else:
            if answer:
                out.append((' '.join(question),' '.join(answer),ids))
                question,answer,ids=[],[],[]
            question.append(r['text'])
    if answer:
        out.append((' '.join(question),' '.join(answer),ids))
    return out
