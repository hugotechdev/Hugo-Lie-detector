"""Apply platform settings after flutter create and copy the shared mobile project."""
from pathlib import Path
import shutil, sys, xml.etree.ElementTree as ET, plistlib, json

dest=Path(sys.argv[1]).resolve()
src=Path(__file__).resolve().parent
shutil.copy(src/'pubspec.yaml',dest/'pubspec.yaml')
shutil.copy(src/'lib'/'main.dart',dest/'lib'/'main.dart')
# Remove the template counter test (not applicable to this project).
test=dest/'test'/'widget_test.dart'
if test.exists():
    test.unlink()
(dest/'test').mkdir(exist_ok=True)
shutil.copy(src/'test'/'version_test.dart',dest/'test'/'version_test.dart')
# The Android part that saves recordings among the phone's own files.
for activity in (dest/'android').rglob('MainActivity.kt'):
    package=next(x for x in activity.read_text().splitlines() if x.startswith('package '))
    activity.write_text((src/'MainActivity.kt').read_text().replace('package PACKAGE',package,1))
manifest=dest/'android'/'app'/'src'/'main'/'AndroidManifest.xml'
if manifest.exists():
    ns='http://schemas.android.com/apk/res/android'
    ET.register_namespace('android',ns)
    tree=ET.parse(manifest)
    root=tree.getroot()
    for permission in ('INTERNET','RECORD_AUDIO','CAMERA'):
        if not any(x.get(f'{{{ns}}}name')=='android.permission.'+permission for x in root.findall('uses-permission')):
            ET.SubElement(root,'uses-permission',{f'{{{ns}}}name':'android.permission.'+permission})
    for feature in ('android.hardware.camera','android.hardware.microphone'):
        if not any(x.get(f'{{{ns}}}name') == feature for x in root.findall('uses-feature')):
            ET.SubElement(root, 'uses-feature', {f'{{{ns}}}name': feature, f'{{{ns}}}required': 'false'})
    app=root.find('application')
    app.set(f'{{{ns}}}label','HUGO Interview')
    app.set(f'{{{ns}}}usesCleartextTraffic','false')
    tree.write(manifest,encoding='utf-8',xml_declaration=True)
    # Use project launcher icon for every standard density; preserve adaptive icon config if template adds it.
    from PIL import Image
    icon=Image.open(src.parent/'app'/'static'/'icon-512.png')
    for density,size in [('mdpi',48),('hdpi',72),('xhdpi',96),('xxhdpi',144),('xxxhdpi',192)]:
        d=manifest.parent/'res'/('mipmap-'+density)
        d.mkdir(parents=True,exist_ok=True)
        icon.resize((size,size),Image.Resampling.LANCZOS).save(d/'ic_launcher.png')
plist=dest/'ios'/'Runner'/'Info.plist'
if plist.exists():
    with plist.open('rb') as f:
        info=plistlib.load(f)
    info['CFBundleDisplayName']='HUGO Interview'
    info['NSMicrophoneUsageDescription']='Record an interview only with informed permission.'
    info['NSCameraUsageDescription']='Record interview video only with informed permission.'
    with plist.open('wb') as f:
        plistlib.dump(info,f)

# Replace iOS template icon images with the HUGO Interview Intelligence application icon.
iconset=dest/'ios'/'Runner'/'Assets.xcassets'/'AppIcon.appiconset'
contents=iconset/'Contents.json'
if contents.exists():
    from PIL import Image
    source=Image.open(src.parent/'app'/'static'/'icon-512.png').convert('RGB')
    for item in json.loads(contents.read_text()).get('images',[]):
        filename=item.get('filename')
        if not filename:
            continue
        dimension=round(float(item.get('size','1024x1024').split('x')[0])*float(item.get('scale','1x').rstrip('x')))
        source.resize((dimension,dimension),Image.Resampling.LANCZOS).save(iconset/filename)
