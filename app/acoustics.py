"""Bounded, local acoustic features. Measurements are not speaker or lie classifications."""
import array, math, statistics, sys, tempfile, shutil
import numpy as np
from pathlib import Path
from . import media

RATE=8000
MAX_SECONDS=120


def periodicity(samples, rate=RATE):
    # Decimate to 4kHz and examine 40ms–80ms frames. This is a coarse
    # normalized autocorrelation, not a validated speaker pitch estimator.
    x=list(samples[::2])
    rate/=2
    if len(x)<240:
        return None
    mean=statistics.mean(x)
    x=[v-mean for v in x]
    if math.sqrt(sum(v*v for v in x)/len(x))<150:
        return None
    scores=[]
    for lag in range(max(2,int(rate/400)),min(len(x)//2,int(rate/65))+1):
        a=x[:-lag]
        b=x[lag:]
        denom=math.sqrt(sum(v*v for v in a)*sum(v*v for v in b))
        scores.append((lag,sum(v*w for v,w in zip(a,b))/denom if denom else 0))
    if not scores:
        return None
    peaks=[(lag,c) for i,(lag,c) in enumerate(scores) if 0<i<len(scores)-1 and c>=scores[i-1][1] and c>=scores[i+1][1] and c>=.8]
    if not peaks:
        return None
    best=max(c for _,c in peaks)
    lag,c=next((lag,c) for lag,c in peaks if c>=max(.8,best-.05))
    return round(rate/lag,1)


def analyse(name,data):
    if not shutil.which('ffmpeg'):
        raise ValueError('Local media decoder is unavailable')
    ext=Path(name).suffix.lower()
    if ext not in media.AUDIO and ext not in media.VIDEO:
        raise ValueError('Audio or video recording required')
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/('input'+ext)
        path.write_bytes(data)
        try:
            raw=media.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe','-i',str(path),'-t',str(MAX_SECONDS),'-vn','-ac','1','-ar',str(RATE),'-f','s16le','pipe:1'],30)
        except Exception as exc:
            raise ValueError('Audio could not be decoded') from exc
    samples=array.array('h')
    samples.frombytes(raw[:len(raw)//2*2])
    if sys.byteorder!='little':
        samples.byteswap()
    if not samples:
        raise ValueError('No audio stream')
    windows=[]
    clipped=0
    energy=0
    for offset in range(0,len(samples),RATE):
        chunk=samples[offset:offset+RATE]
        rms=math.sqrt(sum(v*v for v in chunk)/len(chunk))/32768
        rates=[periodicity(chunk[o:o+640]) for o in (0,2000,4000,6000)]
        valid=[v for v in rates if v is not None]
        signal=np.asarray(chunk,dtype=np.float64)/32768
        spec=np.abs(np.fft.rfft((signal-signal.mean())*np.hanning(len(signal))))**2
        hz=np.fft.rfftfreq(len(signal),1/RATE)
        power=float(spec.sum())
        centroid=None if power<1e-8 else round(float((spec*hz).sum()/power),1)
        zcr=round(float(np.mean(np.signbit(signal[1:])!=np.signbit(signal[:-1]))),4) if len(signal)>1 else 0
        windows.append({'spectral_centroid_hz':centroid,'zero_crossing_rate':zcr,'start_s':offset//RATE,'duration_s':round(len(chunk)/RATE,3),'rms_dbfs':round(20*math.log10(max(rms,1e-6)),1),'periodic_hz':round(statistics.median(valid),1) if valid else None})
        clipped+=sum(abs(v)>=32760 for v in chunk)
        energy+=sum(v*v for v in chunk)
    freq=[w['periodic_hz'] for w in windows if w['periodic_hz'] is not None]
    return {'engine':'local-acoustic-1','decoded_seconds':round(len(samples)/RATE,3),'max_seconds':MAX_SECONDS,'sample_rate_hz':RATE,'rms_dbfs':round(20*math.log10(max(math.sqrt(energy/len(samples))/32768,1e-6)),1),'clipped_percent':round(100*clipped/len(samples),2),'periodic_hz_median':round(statistics.median(freq),1) if freq else None,'periodic_windows':len(freq),'spectral_centroid_hz_median':round(statistics.median([w['spectral_centroid_hz'] for w in windows if w['spectral_centroid_hz'] is not None]),1) if any(w['spectral_centroid_hz'] is not None for w in windows) else None,'windows':windows,'notice':'Periodic frequency estimates describe sound, not intent, emotion, speaker identity, truthfulness or guilt. Silence, noise, music and overlapping voices can change results.'}
