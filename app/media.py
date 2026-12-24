"""Bounded document/media extraction. No emotion or deception inference."""
import os, io, json, tempfile, subprocess, shutil, urllib.request, secrets, math, array, base64, sys
from pathlib import Path
from zipfile import ZipFile
TEXT={'.txt': 'text/plain','.md':'text/markdown','.csv':'text/csv','.json':'application/json'}
DOC={'.pdf':'application/pdf','.docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','.doc':'application/msword','.xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','.xls':'application/vnd.ms-excel'}
IMAGE={'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg'}
AUDIO={'.mp3':'audio/mpeg','.wav':'audio/wav','.m4a':'audio/mp4','.ogg':'audio/ogg','.webm':'audio/webm'}
VIDEO={'.mp4':'video/mp4','.mov':'video/quicktime','.mkv':'video/x-matroska'}
TYPES={**TEXT,**DOC,**IMAGE,**AUDIO,**VIDEO}
LIMIT=20*1024*1024
def media_type(ext):
    return ext in IMAGE or ext in AUDIO or ext in VIDEO
def run(args,timeout=20):
    return subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=True).stdout
def audio_descriptor(path):
    """Observable signal statistics for first 120 seconds; not emotion or deception estimates."""
    try:
        data=run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe','-i',str(path),'-t','120','-vn','-ac','1','-ar','8000','-f','s16le','pipe:1'],25)
        wave=array.array('h')
        wave.frombytes(data[:len(data)//2*2])
        if sys.byteorder!='little':
            wave.byteswap()
        if not wave:
            return {}
        windows=[]
        for offset in range(0,len(wave),4000):
            samples=wave[offset:offset+4000]
            rms=math.sqrt(sum(x*x for x in samples)/max(1,len(samples)))/32768
            windows.append(round(20*math.log10(max(rms,1e-6)),1))
        return {'decoded_seconds':round(len(wave)/8000,2),'window_seconds':.5,'median_window_rms_dbfs':sorted(windows)[len(windows)//2],'quiet_windows_below_minus40_dbfs':sum(x< -40 for x in windows),'total_windows':len(windows),'note':'Low amplitude is not necessarily silence, speech pause or emotion.'}
    except (subprocess.SubprocessError,OSError,ValueError):
        return {'note':'Audio signal decoding unavailable'}
def metadata(path):
    if not shutil.which('ffprobe'):
        return 'Media stored; ffprobe unavailable.'
    try:
        raw=run(['ffprobe','-v','error','-protocol_whitelist','file,pipe','-show_entries','format=duration,size:stream=codec_type,codec_name,width,height,sample_rate','-of','json',str(path)])
        parsed=json.loads(raw.decode())
        if not parsed.get('streams'):
            raise ValueError('No media stream')
        if shutil.which('ffmpeg') and any(x.get('codec_type')=='audio' for x in parsed['streams']):
            parsed['audio_signal']=audio_descriptor(path)
        return 'Observable media metadata only: '+json.dumps(parsed,ensure_ascii=False)[:12000]
    except (subprocess.SubprocessError,OSError):
        raise ValueError('Invalid or unsupported media file')
def video_frames(name,data):
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        raise ValueError('Video frame tools unavailable')
    ext=Path(name).suffix.lower()
    if ext not in VIDEO and ext!='.webm':
        raise ValueError('Video required')
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/('input'+ext)
        path.write_bytes(data)
        info=json.loads(run(['ffprobe','-v','error','-protocol_whitelist','file,pipe','-show_entries','format=duration:stream=codec_type','-of','json',str(path)]))
        if not any(s.get('codec_type')=='video' for s in info.get('streams',[])):
            raise ValueError('No visual stream')
        duration=float(info.get('format',{}).get('duration',0))
        if not math.isfinite(duration) or duration<=0:
            raise ValueError('Unknown duration')
        frames=[]
        for position in (0.1,0.5,0.9):
            t=round(duration*position,2)
            img=run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe','-ss',str(t),'-i',str(path),'-frames:v','1','-vf','scale=384:-2','-f','image2pipe','-vcodec','mjpeg','pipe:1'],20)
            if img and len(img)<500000:
                frames.append({'at_seconds':t,'jpeg_base64':base64.b64encode(img).decode()})
        return frames
def extract(name,data):
    ext=Path(name).suffix.lower()
    if ext not in TYPES:
        raise ValueError('Unsupported file type')
    if ext in TEXT:
        return data.decode('utf-8')[:200000],'text'
    if ext=='.pdf':
        from pypdf import PdfReader
        r=PdfReader(io.BytesIO(data))
        if r.is_encrypted:
            raise ValueError('Encrypted PDF not supported')
        return '\n'.join((p.extract_text() or '')[:12000] for p in r.pages[:40])[:200000],'pdf_text'
    if ext=='.docx':
        with ZipFile(io.BytesIO(data)) as z:
            if len(z.infolist())>250 or sum(f.file_size for f in z.infolist())>50*1024*1024:
                raise ValueError('Document exceeds decompression limit')
        from docx import Document
        d=Document(io.BytesIO(data))
        lines=[p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                lines.append(' | '.join(c.text for c in row.cells))
        return '\n'.join(lines)[:200000],'docx_text'
    if ext in ('.xlsx','.xls'):
        # Never evaluate formulas or follow workbook links. Bound extracted text and scan.
        lines=[]
        total=0
        def append(value):
            nonlocal total
            value=value[:max(0,200000-total)]
            lines.append(value)
            total+=len(value)+1
            return total<200000 and len(lines)<5000
        if ext=='.xlsx':
            with ZipFile(io.BytesIO(data)) as z:
                if len(z.infolist())>1000 or sum(f.file_size for f in z.infolist())>50*1024*1024:
                    raise ValueError('Workbook exceeds decompression limit')
            from openpyxl import load_workbook
            w=load_workbook(io.BytesIO(data),read_only=True,data_only=True,keep_links=False)
            try:
                for sheet in w.worksheets[:30]:
                    if not append('Sheet: '+sheet.title):
                        break
                    for i,row in enumerate(sheet.iter_rows(max_row=min(sheet.max_row or 3000,3000),max_col=min(sheet.max_column or 50,50),values_only=True),1):
                        if any(v is not None for v in row) and not append(str(i)+': '+' | '.join(str(v)[:1000] if v is not None else '' for v in row)):
                            break
                    if total>=200000 or len(lines)>=5000:
                        break
            finally:
                w.close()
        else:
            import xlrd
            w=xlrd.open_workbook(file_contents=data,on_demand=True)
            try:
                for index in range(min(w.nsheets,30)):
                    sheet=w.sheet_by_index(index)
                    if not append('Sheet: '+sheet.name):
                        break
                    for i in range(min(sheet.nrows,3000)):
                        if not append(str(i+1)+': '+' | '.join(str(v)[:1000] for v in sheet.row_values(i,0,min(sheet.ncols,50)))):
                            break
                    if total>=200000 or len(lines)>=5000:
                        break
            finally:
                w.release_resources()
        return '\n'.join(lines)[:200000],('xlsx_text' if ext=='.xlsx' else 'xls_text')
    if ext=='.doc':
        if not shutil.which('antiword'):
            raise ValueError('Legacy Word extractor unavailable; convert to DOCX')
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'input.doc'
            path.write_bytes(data)
            return run(['antiword',str(path)],20).decode('utf-8',errors='replace')[:200000],'doc_text'

    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/('input'+ext)
        path.write_bytes(data)
        if ext in IMAGE:
            if ext=='.png' and not data.startswith(b'\x89PNG\r\n\x1a\n'):
                raise ValueError('Invalid PNG')
            if ext in ('.jpg','.jpeg') and not data.startswith(b'\xff\xd8'):
                raise ValueError('Invalid JPEG')
            if not shutil.which('tesseract'):
                return 'Image stored. OCR engine unavailable.','pending'
            try:
                return run(['tesseract',str(path),'stdout','-l','eng'],25).decode(errors='replace')[:200000],'ocr_unreviewed'
            except (subprocess.SubprocessError,OSError):
                return 'OCR unavailable or failed.','pending'
        return metadata(path),'media_metadata'
def transcribe(name,data,language,diarize=False):
    key=os.getenv('OPENAI_API_KEY')
    if not key:
        raise ValueError('Configure OPENAI_API_KEY for transcription')
    ext=Path(name).suffix.lower()
    if ext not in AUDIO and ext not in VIDEO:
        raise ValueError('Audio or video required')
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/('input'+ext)
        path.write_bytes(data)
        if ext in VIDEO:
            if not shutil.which('ffmpeg'):
                raise ValueError('Video audio conversion requires ffmpeg')
            out=Path(temp)/'audio.mp3'
            try:
                run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe','-i',str(path),'-vn','-t','900','-ac','1','-b:a','64k',str(out)],60)
            except (subprocess.SubprocessError,OSError):
                raise ValueError('Could not extract audio')
            data=out.read_bytes()
            name='audio.mp3'
            ext='.mp3'
        if len(data)>LIMIT:
            raise ValueError('Audio exceeds limit')
        boundary='TIA'+secrets.token_hex(12)
        body=bytearray()
        fields=[('model','gpt-4o-transcribe-diarize' if diarize else os.getenv('OPENAI_TRANSCRIPTION_MODEL','whisper-1')),('language',language)]
        if diarize:
            fields.extend([('response_format','diarized_json'),('chunking_strategy','auto')])
        for k,v in fields:
            body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="audio{ext}"\r\nContent-Type: {TYPES[ext]}\r\n\r\n'.encode())
        body.extend(data)
        body.extend(f'\r\n--{boundary}--\r\n'.encode())
        req=urllib.request.Request('https://api.openai.com/v1/audio/transcriptions',data=bytes(body),headers={'Authorization':'Bearer '+key,'Content-Type':'multipart/form-data; boundary='+boundary},method='POST')
        with urllib.request.urlopen(req,timeout=90) as r:
            result=json.load(r)
        if not isinstance(result.get('text'),str):
            raise ValueError('Invalid transcript')
        if diarize:
            segments=[]
            for item in result.get('segments',[])[:1000]:
                if not isinstance(item,dict):
                    continue
                try:
                    t0,t1=float(item['start']),float(item['end'])
                    if not (math.isfinite(t0) and math.isfinite(t1) and 0<=t0<=t1):
                        continue
                    segments.append({'speaker':str(item['speaker'])[:80],'start':t0,'end':t1,'text':str(item['text'])[:5000]})
                except (KeyError,ValueError,TypeError):
                    continue
            return {'text':result['text'][:200000],'segments':segments}
        return result['text'][:200000]
