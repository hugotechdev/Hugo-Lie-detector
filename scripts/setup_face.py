"""Download the face tracker that runs inside the user's browser and prepare it for app/main.py.

Google MediaPipe Face Mesh 0.4.1633559619 from the npm registry, Apache-2.0.
Three helpers that build code from text are replaced by ordinary functions, so that the page can keep
forbidding that practice (CSP without 'unsafe-eval').
"""
import gzip, hashlib, io, sys, tarfile, time, urllib.request
from pathlib import Path

URL='https://registry.npmjs.org/@mediapipe/face_mesh/-/face_mesh-0.4.1633559619.tgz'
SHA256='a65c9a7509560f29e574c026dc6a667d2154617eb3ba0c287db02350de0c116f'
FILES=('face_mesh.js','face_mesh.binarypb','face_mesh_solution_packed_assets.data','face_mesh_solution_packed_assets_loader.js',
       'face_mesh_solution_simd_wasm_bin.js','face_mesh_solution_simd_wasm_bin.wasm','face_mesh_solution_wasm_bin.js','face_mesh_solution_wasm_bin.wasm')
# (as published, ordinary functions that do the same)
REWRITES=(
    (r'''return new Function("body","return function "+name+"() {\n"+'    "use strict";'+"    return body.apply(this, arguments);\n"+"};\n")(body)''',
     '''return Object.defineProperty(function(){"use strict";return body.apply(this,arguments)},"name",{value:name})'''),
    ('var invokerFunction=new_(Function,args1).apply(null,args2);',
     'var invokerFunction=function(){'
     'if(arguments.length!==argCount-2)throwBindingError("function "+humanName+" called with "+arguments.length+" arguments, expected "+(argCount-2));'
     'var destructors=needsDestructorStack?[]:null,wired=[cppTargetFunc],i;'
     'if(isClassMethodFunc)wired.push(argTypes[1].toWireType(destructors,this));'
     'for(i=2;i<argCount;++i)wired.push(argTypes[i].toWireType(destructors,arguments[i-2]));'
     'var rv=cppInvokerFunc.apply(null,wired);'
     'if(needsDestructorStack)runDestructors(destructors);'
     'else for(i=isClassMethodFunc?1:2;i<argCount;++i)if(argTypes[i].destructorFunction!==null)argTypes[i].destructorFunction(wired[isClassMethodFunc?i:i-1]);'
     'if(returns)return argTypes[0].fromWireType(rv)};'),
    ('var invokerFunction=new_(Function,params).apply(null,args);',
     'var invokerFunction=function(handle,name,destructors,args){'
     'var offset=0,list=[],i;'
     'for(i=1;i<argCount;++i){list.push(types[i]["readValueFromPointer"](args+offset));offset+=types[i]["argPackAdvance"]}'
     'var rv=handle[name].apply(handle,list);'
     'for(i=1;i<argCount;++i)if(types[i]["deleteObject"])types[i]["deleteObject"](list[i-1]);'
     'if(!retType.isVoid)return retType["toWireType"](destructors,rv)};'))
def fetch():
    for attempt in range(4):
        try:
            with urllib.request.urlopen(URL,timeout=120) as r:
                data=r.read()
            if hashlib.sha256(data).hexdigest()==SHA256:
                return data
            print('Checksum mismatch:',URL,file=sys.stderr)
        except OSError as e:
            print('Download failed:',e,file=sys.stderr)
        time.sleep(3*(attempt+1))
    raise SystemExit('Could not download '+URL)
def main():
    target=Path(sys.argv[1])
    target.mkdir(parents=True,exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(fetch()),mode='r:gz') as archive:
        for name in FILES:
            data=archive.extractfile('package/'+name).read()
            if name.endswith('_wasm_bin.js'):
                text=data.decode()
                for published,plain in REWRITES:
                    if text.count(published)!=1:
                        raise SystemExit('Unexpected contents: '+name)
                    text=text.replace(published,plain)
                data=text.encode()
            (target/(name+'.gz')).write_bytes(gzip.compress(data,9,mtime=0))
    print('Face tracker ready in',target)
if __name__=='__main__':
    main()
