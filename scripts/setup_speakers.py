"""Download the two speaker models used by app/speakers.py and check them byte for byte.

Segmentation: pyannote segmentation 3.0, MIT licence, (c) CNRS.
Speaker vectors: WeSpeaker ResNet34-LM trained on VoxCeleb, CC BY 4.0.
"""
import hashlib, io, sys, tarfile, time, urllib.request
from pathlib import Path

BASE='https://github.com/k2-fsa/sherpa-onnx/releases/download/'
ARCHIVE=(BASE+'speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2','24615ee884c897d9d2ba09bb4d30da6bb1b15e685065962db5b02e76e4996488')
SPEAKER=(BASE+'speaker-recongition-models/wespeaker_en_voxceleb_resnet34_LM.onnx','ce2c5db3fb2c438f1d58de35577c951bc27ea0d41ef74968de4a480a1a59e39b')
def fetch(url,digest):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url,timeout=120) as r:
                data=r.read()
            if hashlib.sha256(data).hexdigest()==digest:
                return data
            print('Checksum mismatch:',url,file=sys.stderr)
        except OSError as e:
            print('Download failed:',e,file=sys.stderr)
        time.sleep(3*(attempt+1))
    raise SystemExit('Could not download '+url)
target=Path(sys.argv[1])
target.mkdir(parents=True,exist_ok=True)
with tarfile.open(fileobj=io.BytesIO(fetch(*ARCHIVE)),mode='r:bz2') as archive:
    member=archive.extractfile('sherpa-onnx-pyannote-segmentation-3-0/model.onnx')
    (target/'segmentation.onnx').write_bytes(member.read())
(target/'speaker.onnx').write_bytes(fetch(*SPEAKER))
print('Speaker models ready in',target)
