"""Turns an interview's recordings into a conversation: who spoke, when, and what was said.

One background worker handles interviews in order. Speaker matching runs here; only the audio of each turn
goes to OpenAI, and only with consent. Work already done is kept, so a retry continues where it stopped.
"""
import io, json, queue, tempfile, threading, wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from . import speakers, speech, storage as S

_jobs=queue.Queue()
_worker=None
_start=threading.Lock()

def consent(d,case_id,scope):
    r=d.one('SELECT granted FROM consents WHERE case_id=? AND scope=? ORDER BY created_at DESC,id DESC LIMIT 1',(case_id,scope))
    return bool(r and r['granted'])
def set_state(interview_id,state,note=''):
    with S.db() as d:
        d.run('UPDATE interviews SET transcript_state=?,transcript_note=? WHERE id=?',(state,note[:300],interview_id))
def recover():
    """After a restart nothing is running, so let people start interrupted work again."""
    with S.db() as d:
        d.run("UPDATE interviews SET transcript_state='failed',transcript_note=? WHERE transcript_state IN ('queued','working')",('Interrupted by a restart. Continue to resume. / Ilikatizwa. Bonyeza endelea.',))
def enqueue(interview_id):
    global _worker
    set_state(interview_id,'queued')
    _jobs.put(interview_id)
    with _start:
        if _worker is None or not _worker.is_alive():
            _worker=threading.Thread(target=work,daemon=True,name='transcripts')
            _worker.start()
def work():
    while True:
        interview_id=_jobs.get()
        try:
            process(interview_id)
        except ValueError as e:
            set_state(interview_id,'failed',str(e))
        except Exception:
            set_state(interview_id,'failed','Processing stopped. Try again. / Kazi imesimama. Jaribu tena.')
        finally:
            _jobs.task_done()

def stored_file(d,evidence_id,folder):
    e=d.one('SELECT filename,raw,sha256 FROM tia_evidence WHERE id=?',(evidence_id,))
    data=S.decrypt_bytes(e['raw']) if e else b''
    if not data or S.digest(data)!=e['sha256']:
        raise ValueError('A recording failed its integrity check / Rekodi moja haikupita ukaguzi')
    path=Path(folder)/(evidence_id+Path(e['filename']).suffix.lower())
    path.write_bytes(data)
    return path
def pack(vector):
    return S.encrypt(np.asarray(vector,dtype='<f4').tobytes())
def samples(d,people,folder):
    """Voice samples by participant. A cleared sample is rebuilt from the recorded introduction."""
    known={}
    for p in people:
        if p['voiceprint']:
            known[p['id']]=np.frombuffer(S.decrypt_bytes(p['voiceprint']),dtype='<f4')
        elif p['intro_evidence_id']:
            known[p['id']]=speakers.sample(stored_file(d,p['intro_evidence_id'],folder))
    return known
def recordings(d,interview_id):
    rows=d.all("SELECT m.evidence_id,m.analysed,e.created_at FROM interview_media m JOIN tia_evidence e ON e.id=m.evidence_id WHERE m.interview_id=? AND m.recording_role='answer' ORDER BY e.created_at,e.id",(interview_id,))
    at={}
    for e in d.all("SELECT at_seconds,payload FROM studio_events WHERE interview_id=? AND kind='clip'",(interview_id,)):
        at[json.loads(S.decrypt(e['payload']))['evidence_id']]=e['at_seconds']
    for r in rows:
        r['at']=at.get(r['evidence_id'])
    return sorted(rows,key=lambda r:(r['at'] is None,r['at'] or 0))
def wav(samples_):
    out=io.BytesIO()
    with wave.open(out,'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(speakers.RATE)
        w.writeframes((np.clip(samples_,-1,1)*32767).astype('<i2').tobytes())
    return out.getvalue()

def process(interview_id):
    with S.db() as d:
        inv=S.unseal('interviews',d.one('SELECT * FROM interviews WHERE id=?',(interview_id,)))
        if not inv or not consent(d,inv['case_id'],'media'):
            raise ValueError('Recording consent required / Ridhaa ya kurekodi inahitajika')
        people=S.unseal('participants',d.all('SELECT * FROM participants WHERE interview_id=? ORDER BY created_at,id',(interview_id,)))
        clips=recordings(d,interview_id)
    if not clips:
        raise ValueError('No recordings yet / Hakuna rekodi bado')
    fresh=[c for c in clips if not c['analysed']]
    with tempfile.TemporaryDirectory() as folder:
        if fresh:
            separate(interview_id,people,clips,fresh,folder)
        write_text(interview_id,inv,people,folder)
    with S.db() as d:
        left=d.one("SELECT COUNT(*) AS n FROM utterances WHERE interview_id=? AND text_state='failed'",(interview_id,))['n']
        waiting=d.one("SELECT COUNT(*) AS n FROM utterances WHERE interview_id=? AND text_state='pending'",(interview_id,))['n']
    if left:
        set_state(interview_id,'ready',f'{left} parts were not written. Continue to retry. / Sehemu {left} hazijaandikwa. Bonyeza endelea.')
    elif waiting:
        set_state(interview_id,'ready','Speakers are separated. Type the words, or allow external AI to write them. / Wasemaji wametenganishwa. Andika maneno mwenyewe, au ruhusu AI ya nje iyaandike.')
    else:
        set_state(interview_id,'ready')
def separate(interview_id,people,clips,fresh,folder):
    if not speakers.ready():
        raise ValueError('Speaker separation is not installed on this server / Kutenganisha wasemaji hakujawekwa kwenye server')
    with S.db() as d:
        known=samples(d,people,folder)
        used=max([int(r['voice_key'][2:]) for r in d.all("SELECT DISTINCT voice_key FROM utterances WHERE interview_id=? AND voice_key LIKE 'v:%'",(interview_id,))],default=0)
    items=[]
    for n,c in enumerate(fresh):
        set_state(interview_id,'working',f'speakers {n+1}/{len(fresh)}')
        with S.db() as d:
            path=stored_file(d,c['evidence_id'],folder)
        for x in speakers.pieces(path):
            items.append({**x,'clip':c['evidence_id']})
    # Neighbours are compared within a clip, so each clip keeps its own clock while grouping spans all of them.
    offset={}
    end=0
    for c in clips:
        offset[c['evidence_id']]=c['at'] if c['at'] is not None else end
        own=[x['end'] for x in items if x['clip']==c['evidence_id']]
        end=max(end,offset[c['evidence_id']]+(max(own) if own else 0))
    for x in items:
        x['start']+=offset[x['clip']]
        x['end']+=offset[x['clip']]
    speakers.assign(items,known,len(people) if not known and len(people)>1 else None)
    with S.db() as d:
        for t in speakers.turns(items):
            key=t['key']
            if key.startswith('v:'):
                key=f"v:{int(key[2:])+used}"
            base=offset[t['clip']]
            d.run('INSERT INTO utterances(id,interview_id,evidence_id,clip_at,start_s,end_s,voice_key,participant_id,sure,text,text_state,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(S.uid(),interview_id,t['clip'],base,round(t['start']-base,2),round(t['end']-base,2),key,key[2:] if key.startswith('p:') else None,int(t['sure']),'','pending',S.now()))
        for c in fresh:
            d.run('UPDATE interview_media SET analysed=1 WHERE evidence_id=?',(c['evidence_id'],))
def write_text(interview_id,inv,people,folder):
    with S.db() as d:
        if not speech.configured() or not consent(d,inv['case_id'],'external_ai'):
            return
        rows=d.all("SELECT id,evidence_id,start_s,end_s FROM utterances WHERE interview_id=? AND text_state IN ('pending','failed') ORDER BY clip_at,start_s",(interview_id,))
    names=[p['name'] for p in people]
    context='Interview in Kiswahili, sometimes mixed with English. '+(inv.get('objective') or '')
    done=0
    for clip in dict.fromkeys(r['evidence_id'] for r in rows):
        with S.db() as d:
            if not consent(d,inv['case_id'],'external_ai'):
                return   # withdrawn while working: nothing more is sent
            audio=speakers.decode(stored_file(d,clip,folder))
        own=[r for r in rows if r['evidence_id']==clip]
        def one(r):
            a,b=max(0,int((r['start_s']-.15)*speakers.RATE)),int((r['end_s']+.2)*speakers.RATE)
            try:
                return r['id'],speech.transcribe(wav(audio[a:b]),context=context,terms=names),'done'
            except speech.SpeechError:
                return r['id'],'','failed'
        with ThreadPoolExecutor(4) as pool:
            for i,text,state in pool.map(one,own):
                done+=1
                with S.db() as d:
                    d.run('UPDATE utterances SET text=?,text_state=? WHERE id=? AND edited=0',(S.encrypt(text) if text else '',state,i))
        set_state(interview_id,'working',f'text {done}/{len(rows)}')

def conversation(d,interview_id):
    rows=S.unseal('utterances',d.all('SELECT id,evidence_id,clip_at,start_s,end_s,voice_key,participant_id,sure,text,text_state,edited,claim_id FROM utterances WHERE interview_id=? ORDER BY clip_at,start_s,id',(interview_id,)))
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
