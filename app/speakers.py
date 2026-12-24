"""Who is speaking, worked out on this server. Voice samples never leave it.

Participants introduce themselves before the interview. Each stretch of speech is compared with those
samples. Without samples, voices are only grouped, and a person says who each group is.
Results are suggestions for review, not proof of identity.
"""
import os, threading
from pathlib import Path
import numpy as np
from . import media

RATE=16000
SURE=.35          # below this similarity the match is shown for checking
MARGIN=.12        # the best match must beat the next one by this much
MIN_SAMPLE=1.5    # seconds of speech needed in an introduction
_lock=threading.Lock()
_models={}

def files():
    root=Path(os.getenv('HLD_SPEAKER_MODELS','/opt/hld-models'))
    return root/'segmentation.onnx',root/'speaker.onnx'
def ready():
    import importlib.util
    return importlib.util.find_spec('sherpa_onnx') is not None and all(f.is_file() for f in files())
def load():
    """Load both models once. Calls are serialized by the caller's lock."""
    if not _models:
        import sherpa_onnx as so
        segmentation,speaker=(str(f) for f in files())
        embedding=so.SpeakerEmbeddingExtractorConfig(model=speaker,num_threads=2)
        _models['voice']=so.SpeakerEmbeddingExtractor(embedding)
        _models['speech']=so.OfflineSpeakerDiarization(so.OfflineSpeakerDiarizationConfig(
            segmentation=so.OfflineSpeakerSegmentationModelConfig(pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(model=segmentation),num_threads=2),
            embedding=embedding,clustering=so.FastClusteringConfig(num_clusters=-1,threshold=.5),min_duration_on=.2,min_duration_off=.1))
    return _models
def decode(path):
    """Mono 16 kHz samples. Interview clips are about a minute; an uploaded file is read for at most 30."""
    raw=media.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe','-i',str(path),'-t','1800','-vn','-ac','1','-ar',str(RATE),'-f','s16le','pipe:1'],120)
    return np.frombuffer(raw[:len(raw)//2*2],dtype='<i2').astype(np.float32)/32768
def voice(samples):
    model=_models['voice']
    stream=model.create_stream()
    stream.accept_waveform(RATE,samples)
    stream.input_finished()
    v=np.asarray(model.compute(stream),dtype=np.float32)
    return v/max(float(np.linalg.norm(v)),1e-9)
def loudness(samples,step=.02):
    n=int(RATE*step)
    frames=samples[:len(samples)//n*n].reshape(-1,n)
    return 20*np.log10(np.sqrt((frames**2).mean(axis=1))+1e-7) if len(frames) else np.zeros(0)
def speech(samples):
    """Stretches of speech, cut again at short pauses because people usually swap turns there."""
    found=_models['speech'].process(samples).sort_by_start_time()
    spans=[]
    for s in found:
        if spans and s.start<=spans[-1][1]+.05:
            spans[-1][1]=max(spans[-1][1],s.end)
        else:
            spans.append([s.start,s.end])
    level=loudness(samples)
    if not len(level):
        return []
    floor=np.percentile(level,10)
    quiet=level<min(floor+10,np.percentile(level,90)-15)
    out=[]
    for a,b in spans:
        i,end=int(a/.02),min(int(b/.02),len(quiet))
        start=i
        while i<end:
            if quiet[i]:
                j=i
                while j<end and quiet[j]:
                    j+=1
                if j-i>=10:   # 0.2 s
                    if i>start:
                        out.append((start*.02,i*.02))
                    start=j
                i=j
            else:
                i+=1
        if end>start:
            out.append((start*.02,end*.02))
    return [(a,b) for a,b in out if b-a>=.2]
def sample(path):
    """Voice sample from an introduction. Raises ValueError with a message for the person recording."""
    samples=decode(path)
    with _lock:
        load()
        spans=speech(samples)
        if sum(b-a for a,b in spans)<MIN_SAMPLE:
            raise ValueError('Too little speech. Say the whole sentence, close to the phone. / Maneno ni machache. Sema sentensi yote karibu na simu.')
        return voice(np.concatenate([samples[int(a*RATE):int(b*RATE)] for a,b in spans]))
def pieces(path):
    """Speech stretches of one recording, each with its voice vector (None when too short to judge)."""
    samples=decode(path)
    with _lock:
        load()
        return [{'start':round(a,2),'end':round(b,2),'voice':voice(samples[int(a*RATE):int(b*RATE)]) if b-a>=.6 else None} for a,b in speech(samples)]
def group(vectors,count=None,threshold=.45):
    """Average-link grouping. Stops at `count` groups, or when no two groups are similar enough."""
    groups=[[i] for i in range(len(vectors))]
    if not groups:
        return []
    m=np.stack(vectors)
    near=m@m.T
    while len(groups)>1:
        best,pair=-2,None
        for i in range(len(groups)):
            for j in range(i+1,len(groups)):
                v=near[np.ix_(groups[i],groups[j])].mean()
                if v>best:
                    best,pair=v,(i,j)
        if (count and len(groups)<=count) or (not count and best<threshold):
            break
        groups[pair[0]]+=groups.pop(pair[1])
    label=[0]*len(vectors)
    for k,g in enumerate(sorted(groups,key=min)):
        for i in g:
            label[i]=k
    return label
def assign(items,known,count=None):
    """Give every piece a voice key. `known` maps participant ids to samples.

    Keys are 'p:<participant>' for a match, or 'v:<n>' for a voice nobody has claimed yet.
    """
    judged=[x for x in items if x['voice'] is not None]
    if known:
        ids=list(known)
        refs=np.stack([known[i] for i in ids])
        for x in judged:
            score=refs@x['voice']
            order=np.argsort(-score)
            top=float(score[order[0]])
            second=float(score[order[1]]) if len(ids)>1 else -1
            x['key']='p:'+ids[order[0]]
            x['sure']=top>=SURE and top-second>=MARGIN
    else:
        # Group on longer pieces; short ones join the closest group.
        firm=[x for x in judged if x['end']-x['start']>=1.2] or judged
        label=group([x['voice'] for x in firm[:400]],count)
        centres={k:np.mean([x['voice'] for x,n in zip(firm,label) if n==k],axis=0) for k in set(label)}
        for x in judged:
            k=max(centres,key=lambda n:float(centres[n]@x['voice']))
            x['key'],x['sure']=f'v:{k+1}',False
    # Too short to judge: follow the neighbour that is closest in time.
    for n,x in enumerate(items):
        if x['voice'] is None:
            near=[y for y in items[max(0,n-4):n+5] if y.get('key') and y['voice'] is not None]
            y=min(near,key=lambda y:max(y['start']-x['end'],x['start']-y['end'],0),default=None)
            x['key'],x['sure']=(y['key'] if y else 'v:1'),False
    return items
def turns(items,gap=1.5,longest=45):
    """Join neighbouring pieces of one voice, so a turn reads as a turn."""
    out=[]
    for x in items:
        last=out[-1] if out else None
        if last and last['key']==x['key'] and last['clip']==x['clip'] and x['start']-last['end']<=gap and x['end']-last['start']<=longest:
            last['end']=x['end']
            last['sure']=last['sure'] or x['sure']
        else:
            out.append({k:x[k] for k in ('clip','start','end','key','sure')})
    return out
