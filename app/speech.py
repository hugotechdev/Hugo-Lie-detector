"""Speech to text through OpenAI. Used only after the case records external AI consent."""
import json, os, secrets, tempfile, time, urllib.error, urllib.request
from pathlib import Path
from . import media

URL='https://api.openai.com/v1/audio/transcriptions'
class SpeechError(ValueError):
    """A message that is safe to show; provider details are never passed on."""

def configured():
    return bool(os.getenv('OPENAI_API_KEY'))
def model():
    """whisper-1 and the gpt-4o models shut down on 26 February 2027; old settings use their successor."""
    chosen=os.getenv('OPENAI_TRANSCRIPTION_MODEL','').strip()
    return chosen if chosen and not chosen.startswith(('whisper','gpt-4o')) else 'gpt-transcribe'
def clean_terms(terms):
    out=[]
    for t in terms:
        t=' '.join(str(t).replace('<',' ').replace('>',' ').split())[:80]
        if t and t not in out:
            out.append(t)
    return out[:50]
def transcribe(audio,filename='audio.wav',mime='audio/wav',languages=('sw','en'),context='',terms=(),tries=3):
    key=os.getenv('OPENAI_API_KEY')
    if not key:
        raise SpeechError('Transcription is not configured / Huduma ya kuandika sauti haijawashwa')
    boundary='HII'+secrets.token_hex(12)
    fields=[('model',model()),('response_format','json'),*[('languages[]',x) for x in languages],*[('keywords[]',x) for x in clean_terms(terms)]]
    if context:
        fields.append(('prompt',context[:800]))
    body=bytearray()
    for name,value in fields:
        body+=f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    body+=f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\nContent-Type: {mime}\r\n\r\n'.encode()+audio+f'\r\n--{boundary}--\r\n'.encode()
    for attempt in range(tries):
        request=urllib.request.Request(URL,data=bytes(body),headers={'Authorization':'Bearer '+key,'Content-Type':'multipart/form-data; boundary='+boundary},method='POST')
        try:
            with urllib.request.urlopen(request,timeout=90) as reply:
                text=json.load(reply).get('text')
            if not isinstance(text,str):
                raise SpeechError('Invalid transcript')
            return text.strip()[:200000]
        except urllib.error.HTTPError as e:
            if e.code in (401,403):
                raise SpeechError('OpenAI refused the API key / OpenAI imekataa API key') from None
            if e.code==404:
                raise SpeechError('The transcription model is not available to this OpenAI account / Model ya kuandika sauti haipatikani kwenye akaunti hii ya OpenAI') from None
            if e.code!=429 and e.code<500:
                raise SpeechError('OpenAI could not read this recording / OpenAI haikuweza kusoma rekodi hii') from None
        except (OSError,json.JSONDecodeError):
            pass
        if attempt+1<tries:
            time.sleep(2*(attempt+1))
    raise SpeechError('OpenAI is busy or unreachable. Try again later. / OpenAI haipatikani kwa sasa. Jaribu tena baadaye.')
def transcribe_file(name,data):
    """A whole stored recording, up to 15 minutes, as one text."""
    with tempfile.TemporaryDirectory() as folder:
        source=Path(folder)/('input'+Path(name).suffix.lower())
        source.write_bytes(data)
        try:
            audio=media.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe','-i',str(source),'-vn','-t','900','-ac','1','-b:a','64k','-f','mp3','pipe:1'],90)
        except Exception:
            raise SpeechError('Could not extract audio / Sauti haikupatikana kwenye faili') from None
    return transcribe(audio,'audio.mp3','audio/mpeg')
