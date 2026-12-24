"""Explicit opt-in retrieval of pinned-version Google MediaPipe public task files.
Review model terms and notices before distribution. Never sends case data.
"""
import os, sys, hashlib, urllib.request, io, zipfile
from pathlib import Path
MODELS={
 'face_landmarker.task':'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task',
 'pose_landmarker_lite.task':'https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task',
}
def main():
    dest=Path(sys.argv[1])
    dest.mkdir(parents=True,exist_ok=True)
    for name,url in MODELS.items():
        with urllib.request.urlopen(url,timeout=60) as r:
            data=r.read(30*1024*1024+1)
        if not data or len(data)>30*1024*1024 or not zipfile.is_zipfile(io.BytesIO(data)):
            raise RuntimeError('Unexpected model bundle: '+name)
        # Log the exact retrieved version digest; optionally verify against user-approved digest.
        digest=hashlib.sha256(data).hexdigest()
        expected=os.getenv('HLD_'+('FACE' if name.startswith('face') else 'POSE')+'_SHA256','')
        if expected and digest!=expected.lower():
            raise RuntimeError('Model digest mismatch: '+name)
        (dest/name).write_bytes(data)
        print(name,digest)
if __name__=='__main__':
    main()
