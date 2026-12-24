"""Local video observations; optional MediaPipe geometry. No identification or mental-state inference."""
import math, os, shutil, tempfile
from pathlib import Path
from contextlib import ExitStack
import numpy as np
from . import media

WIDTH,HEIGHT,FPS,MAX_SECONDS=320,240,2,30

def model_status():
    import importlib.util
    runtime=importlib.util.find_spec('mediapipe') is not None
    def ready(key):
        path=os.getenv(key,'')
        return runtime and bool(path) and Path(path).is_file()
    return {'frame_motion':bool(shutil.which('ffmpeg')),
            'face_landmarks':ready('HLD_FACE_MODEL'),'pose_landmarks':ready('HLD_POSE_MODEL'),
            'note':'Landmark models must be separately installed and approved. No identity or emotion classification.'}

def distance(a,b):
    return math.hypot(a.x-b.x,a.y-b.y)

def geometry(result,kind):
    if kind=='face':
        faces=result.face_landmarks
        if len(faces)!=1:
            return {'faces':len(faces)}
        f=faces[0]
        scale=distance(f[33],f[263])
        if scale<=1e-5:
            return {'faces':1}
        return {'faces':1,'lip_open_ratio':round(distance(f[13],f[14])/scale,4),
                'eye_open_ratio':round((distance(f[159],f[145])+distance(f[386],f[374]))/(2*scale),4),
                'nose_xy':[round(f[1].x,4),round(f[1].y,4)]}
    poses=result.pose_landmarks
    if len(poses)!=1:
        return {'poses':len(poses)}
    # Report coordinates only for reliably visible landmarks. Do not track people across a crowd.
    p=poses[0]
    out={'poses':1}
    for key,idx in [('left_shoulder',11),('right_shoulder',12),('left_wrist',15),('right_wrist',16),('left_hip',23),('right_hip',24)]:
        x=p[idx]
        if x.visibility is not None and x.visibility>=.6:
            out[key]=[round(x.x,4),round(x.y,4)]
    return out

def analyse(name,data):
    if not shutil.which('ffmpeg'):
        raise ValueError('Local video decoder unavailable')
    ext=Path(name).suffix.lower()
    if ext not in media.VIDEO and ext!='.webm':
        raise ValueError('Video required')
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/('input'+ext)
        path.write_bytes(data)
        try:
            raw=media.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe','-i',str(path),'-t',str(MAX_SECONDS),'-an','-vf',f'fps={FPS},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2','-pix_fmt','rgb24','-f','rawvideo','-threads','1','pipe:1'],45)
        except Exception as e:
            raise ValueError('Video could not be decoded') from e
    stride=WIDTH*HEIGHT*3
    n=min(len(raw)//stride,FPS*MAX_SECONDS)
    if not n:
        raise ValueError('No video frames')
    status=model_status()
    errors=[]
    rows=[]
    prev=None
    with ExitStack() as stack:
        face=pose=mp=None
        if status['face_landmarks'] or status['pose_landmarks']:
            try:
                import mediapipe as mp
                from mediapipe.tasks import python as task_python
                from mediapipe.tasks.python import vision
                def build(kind,key):
                    opts=task_python.BaseOptions(model_asset_path=os.environ[key])
                    if kind=='face':
                        return stack.enter_context(vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=opts,running_mode=vision.RunningMode.VIDEO,num_faces=2)))
                    return stack.enter_context(vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(base_options=opts,running_mode=vision.RunningMode.VIDEO,num_poses=2)))
                if status['face_landmarks']:
                    try:
                        face=build('face','HLD_FACE_MODEL')
                    except Exception:
                        errors.append('Face model load failed')
                if status['pose_landmarks']:
                    try:
                        pose=build('pose','HLD_POSE_MODEL')
                    except Exception:
                        errors.append('Pose model load failed')
            except Exception:
                errors.append('Landmark runtime failed')
        for i in range(n):
            arr=np.frombuffer(raw,dtype=np.uint8,count=stride,offset=i*stride).reshape(HEIGHT,WIDTH,3)
            gray=arr.mean(axis=2)
            row={'at_seconds':i/FPS,'mean_luminance':round(float(gray.mean()),2),'dark_pixel_percent':round(100*float((gray<32).mean()),2),
                 'frame_change_percent':None if prev is None else round(100*float((np.abs(gray-prev)>20).mean()),2)}
            prev=gray
            if mp is not None and (face or pose):
                image=mp.Image(image_format=mp.ImageFormat.SRGB,data=np.ascontiguousarray(arr))
                for kind,det in [('face',face),('pose',pose)]:
                    if det:
                        try:
                            row[kind]=geometry(det.detect_for_video(image,int(i*1000/FPS)),kind)
                        except Exception:
                            row[kind]={'unavailable':True}
            rows.append(row)
    return {'engine':'local-video-observation-1','sample_fps':FPS,'sampled_frames':n,'max_seconds':MAX_SECONDS,
            'models':{'face_used':face is not None,'pose_used':pose is not None},'model_errors':errors,
            'frames':rows,'notice':'Frame change includes camera motion, lighting, background and subject movement. Landmark geometry is not eye gaze, emotion, motive or truthfulness.'}

# Stateless image-mode geometry for the consented live camera preview.
# Cache models per worker and serialize calls; no frames or identities retained.
import threading
_live_lock=threading.Lock()
_live_models={}
def live_geometry(data):
    import io
    from PIL import Image
    with Image.open(io.BytesIO(data)) as im:
        if im.width*im.height>1280*1280:
            raise ValueError('Frame too large')
        im.thumbnail((640,640))
        arr=np.ascontiguousarray(im.convert('RGB'))
    status=model_status()
    out={'face':None,'pose':None,'notice':'Geometric observations only; no truth, intent or emotion inference.'}
    if not (status['face_landmarks'] or status['pose_landmarks']):
        return out
    import mediapipe as mp
    from mediapipe.tasks import python as tp
    from mediapipe.tasks.python import vision as mv
    with _live_lock:
        image=mp.Image(image_format=mp.ImageFormat.SRGB,data=arr)
        for kind,key in [('face','HLD_FACE_MODEL'),('pose','HLD_POSE_MODEL')]:
            if not status[kind+'_landmarks']:
                continue
            if kind not in _live_models:
                opts=tp.BaseOptions(model_asset_path=os.environ[key])
                if kind=='face':
                    _live_models[kind]=mv.FaceLandmarker.create_from_options(mv.FaceLandmarkerOptions(base_options=opts,num_faces=2))
                else:
                    _live_models[kind]=mv.PoseLandmarker.create_from_options(mv.PoseLandmarkerOptions(base_options=opts,num_poses=2))
            r=_live_models[kind].detect(image)
            g=geometry(r,kind)
            if kind=='face' and g.get('faces')==1:
                f=r.face_landmarks[0]
                chains=[[70,63,105,66,107],[336,296,334,293,300],[33,160,158,133,153,144,33],[362,385,387,263,373,380,362],[168,1,2],[61,39,0,269,291,405,17,181,61],[234,172,152,397,454]]
                g['paths']=[[[round(f[j].x,4),round(f[j].y,4)] for j in chain] for chain in chains]
            out[kind]=g
    return out
