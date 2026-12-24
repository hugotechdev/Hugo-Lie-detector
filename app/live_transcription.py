"""Consent-gated server relay for live transcription. No inferred speaker identity or truth scores."""
import asyncio, base64, json, time
from contextlib import asynccontextmanager
from websockets.asyncio.client import connect

PCM_RATE=24000
BYTES_PER_SECOND=PCM_RATE*2
MAX_SECONDS=300
COMMIT_BYTES=BYTES_PER_SECOND*8
MIN_COMMIT_BYTES=BYTES_PER_SECOND//10
MAX_CHUNK_BYTES=BYTES_PER_SECOND
UPSTREAM_URL='wss://api.openai.com/v1/realtime?intent=transcription'

def session_configuration(language):
    languages=['sw','en'] if language=='both' else [language]
    return {'type':'session.update','session':{'type':'transcription','audio':{'input':{
        'format':{'type':'audio/pcm','rate':PCM_RATE},
        'transcription':{'model':'gpt-live-transcribe','languages':languages},
        'turn_detection':None}}}}

@asynccontextmanager
async def connect_provider(key,safety_id):
    async with connect(UPSTREAM_URL,additional_headers={'Authorization':'Bearer '+key,'OpenAI-Safety-Identifier':safety_id},open_timeout=15,close_timeout=3,max_size=1024*1024) as upstream:
        yield upstream

class StreamError(Exception):
    pass

async def relay(client,upstream,language,authorize):
    """Only audio bytes and control messages can reach the provider. No raw audio is retained."""
    async def upstream_json():
        return json.loads(await upstream.recv())
    async def wait_type(kind):
        async with asyncio.timeout(15):
            while True:
                event=await upstream_json()
                if event.get('type')=='error':
                    raise StreamError('Provider rejected transcription configuration')
                if event.get('type')==kind:
                    return
    async def send(event):
        await upstream.send(json.dumps(event,separators=(',',':')))
    await wait_type('session.created')
    await send(session_configuration(language))
    await wait_type('session.updated')
    if not await authorize():
        raise StreamError('Session or consent is no longer valid')
    await client.send_json({'type':'ready','model':'gpt-live-transcribe','sample_rate':PCM_RATE,'max_seconds':MAX_SECONDS})
    started=time.monotonic()
    total=0
    buffered=0
    commit_count=0
    committed=[]
    complete=set()
    changed=asyncio.Event()

    async def commit():
        nonlocal buffered,commit_count
        if not buffered:
            return
        if buffered<MIN_COMMIT_BYTES:
            pad=bytes(MIN_COMMIT_BYTES-buffered)
            await send({'type':'input_audio_buffer.append','audio':base64.b64encode(pad).decode('ascii')})
        await send({'type':'input_audio_buffer.commit'})
        commit_count+=1
        buffered=0

    async def browser_to_provider():
        nonlocal total,buffered
        last_check=time.monotonic()
        while True:
            remaining=MAX_SECONDS-(time.monotonic()-started)
            if remaining<=0:
                await commit()
                return
            try:
                message=await asyncio.wait_for(client.receive(),timeout=min(remaining,2))
            except asyncio.TimeoutError:
                if not await authorize():
                    raise StreamError('Session or consent was withdrawn')
                last_check=time.monotonic()
                continue
            if message['type']=='websocket.disconnect':
                raise StreamError('Browser disconnected')
            if time.monotonic()-last_check>=1:
                if not await authorize():
                    raise StreamError('Session or consent was withdrawn')
                last_check=time.monotonic()
            chunk=message.get('bytes')
            if chunk is not None:
                if not chunk or len(chunk)%2 or len(chunk)>MAX_CHUNK_BYTES:
                    raise StreamError('Invalid audio chunk')
                total+=len(chunk)
                # Enforce wall-clock pacing, burst tolerance, and an absolute budget.
                elapsed=time.monotonic()-started
                if total>BYTES_PER_SECOND*MAX_SECONDS or total>BYTES_PER_SECOND*(elapsed+3):
                    raise StreamError('Audio stream exceeded the permitted rate or duration')
                await send({'type':'input_audio_buffer.append','audio':base64.b64encode(chunk).decode('ascii')})
                buffered+=len(chunk)
                if buffered>=COMMIT_BYTES:
                    await commit()
            else:
                text=message.get('text','')
                if len(text)>128:
                    raise StreamError('Invalid control message')
                try:
                    control=json.loads(text)
                except (ValueError,TypeError):
                    raise StreamError('Invalid control message')
                if control=={'type':'commit'}:
                    if buffered>=MIN_COMMIT_BYTES:
                        await commit()
                elif control=={'type':'stop'}:
                    await commit()
                    return
                else:
                    raise StreamError('Unsupported control message')

    async def provider_to_browser():
        while True:
            e=await upstream_json()
            kind=e.get('type')
            iid=e.get('item_id')
            if kind=='error':
                raise StreamError('Transcription provider error')
            if not isinstance(iid,str) or not 1<=len(iid)<=200:
                continue
            if kind=='input_audio_buffer.committed':
                if iid not in committed:
                    committed.append(iid)
                    await client.send_json({'type':'committed','item_id':iid,'sequence':len(committed)-1})
                changed.set()
            elif kind=='conversation.item.input_audio_transcription.delta':
                delta=e.get('delta','')
                if isinstance(delta,str):
                    await client.send_json({'type':'delta','item_id':iid,'delta':delta[:10000]})
            elif kind=='conversation.item.input_audio_transcription.completed':
                transcript=e.get('transcript','')
                if not isinstance(transcript,str):
                    raise StreamError('Invalid provider transcription')
                complete.add(iid)
                changed.set()
                await client.send_json({'type':'completed','item_id':iid,'transcript':transcript[:30000]})
            elif kind=='conversation.item.input_audio_transcription.failed':
                complete.add(iid)
                changed.set()
                await client.send_json({'type':'failed','item_id':iid})

    sender=asyncio.create_task(browser_to_provider())
    receiver=asyncio.create_task(provider_to_browser())
    try:
        done,_=await asyncio.wait((sender,receiver),return_when=asyncio.FIRST_COMPLETED)
        if receiver in done:
            await receiver
            raise StreamError('Provider disconnected')
        await sender
        await client.send_json({'type':'finishing'})
        deadline=time.monotonic()+15
        while len(committed)<commit_count or not set(committed).issubset(complete):
            if receiver.done():
                await receiver
                raise StreamError('Provider disconnected')
            if not await authorize():
                raise StreamError('Session or consent was withdrawn')
            if time.monotonic()>=deadline:
                raise StreamError('Some transcript segments did not finalize; review the partial text')
            changed.clear()
            try:
                await asyncio.wait_for(changed.wait(),timeout=1)
            except asyncio.TimeoutError:
                pass
        await client.send_json({'type':'finished','segments':len(committed)})
    finally:
        for task in (sender,receiver):
            if not task.done():
                task.cancel()
        await asyncio.gather(sender,receiver,return_exceptions=True)
