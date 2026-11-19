"""Fetch the fixed, verified toolchain. Run explicitly; API requests never download binaries."""
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parent
PINNED = {
    'clang': (31214472, '3c0910b3ed586e50c5a7d8d597db94bb80991db7'),
    'lld': (19490094, 'c1f29067d9b35cc8a5ca3c921cae419e36f99596'),
    'memfs': (345442, '21455235f3d627e9f749223c29ae0c454855fd40'),
    'sysroot.tar': (9297920, '29235cde546a96dd14ad09a77e6d6dbac0c7d1af'),
    'shared.js': (23973, '2304ea301c2e1f1cf132340116ca9d5829c187cf'),
    'LICENSE': (11358, 'd645695673349e3947e8e5ae42332d0ac3164cd7'),
    'LICENSE.llvm': (15140, '24806ab4c9eb291db4d28e159901f7a0901b9fd1'),
}
COMMIT = '648c4a89997a351eef75cdaec3ef5b89d4937dec'


def valid(data, size, oid):
    return len(data) == size and hashlib.sha1(f'blob {size}\0'.encode()+data).hexdigest() == oid


def main():
    manifest={'repository':'https://github.com/binji/wasm-clang','commit':COMMIT,'files':{}}
    for name,(size,oid) in PINNED.items():
        dest=ROOT/('vendor' if name in ('shared.js','LICENSE','LICENSE.llvm') else '.runtime')/name
        data=dest.read_bytes() if dest.exists() else b''
        if not valid(data,size,oid):
            for attempt in range(3):
                print('Downloading',name,'attempt',attempt+1,flush=True)
                request=urllib.request.Request(f'https://raw.githubusercontent.com/binji/wasm-clang/{COMMIT}/{name}?verified={attempt}',headers={'Accept-Encoding':'identity'})
                chunks=[]
                with urllib.request.urlopen(request,timeout=45) as response:
                    received=0
                    while chunk:=response.read(1024*1024):
                        chunks.append(chunk);received+=len(chunk)
                        if received>size:raise ValueError('Unexpected asset size')
                data=b''.join(chunks)
                if valid(data,size,oid):break
            if not valid(data,size,oid):raise ValueError(f'Incomplete or corrupt toolchain asset: {name}')
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(data)
        manifest['files'][name]={'sha256':hashlib.sha256(data).hexdigest(),'bytes':size,'path':dest.relative_to(ROOT).as_posix()}
        print('Verified',name,size,flush=True)
    (ROOT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()
