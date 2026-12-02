import shutil
import struct
from pathlib import Path

import numpy as np
from PIL import Image

OBS = np.dtype([("xy","<f8",(2,)),("point","<i8")])
TRACK = np.dtype([("image","<i4"),("index","<i4")])


def count(f):
    return struct.unpack("<Q",f.read(8))[0]


def shots(folder):
    with (folder/"images.bin").open("rb") as f:
        for _ in range(count(f)):
            head=f.read(64)
            ident,*pose,cam=struct.unpack("<i7di",head)
            name=bytearray()
            while True:
                ch=f.read(1)
                if not ch:
                    raise ValueError("Unexpected EOF in COLMAP image name")
                if ch==b"\0":
                    break
                name.extend(ch)
            yield ident,pose,cam,name.decode("utf-8"),np.frombuffer(f.read(24*count(f)),OBS).copy()


def write_shot(f,ident,pose,cam,name,obs):
    f.write(struct.pack("<i7di",ident,*pose,cam)+name.encode("utf-8")+b"\0"+struct.pack("<Q",len(obs)))
    f.write(obs.tobytes())


def mask_dataset(project, masks, out):
    src=project/"reconstruction/sparse/0"
    rows=list(shots(src))
    dest=out/"sparse/0"
    dest.mkdir(parents=True)
    ims=out/"images"
    ims.mkdir()
    valid={}
    for ident,pose,cam,name,obs in rows:
        if Path(name).name!=name:
            raise ValueError("Expected flat normalized frame names")
        with Image.open(project/"images"/name) as source, Image.open(masks/Path(name).with_suffix(".png")) as mask:
            if source.size!=mask.size:
                raise ValueError(f"Mask size mismatch for {name}")
            alpha=mask.getchannel("A") if "A" in mask.getbands() else mask.convert("L")
            a=np.asarray(alpha)>127
            if not (0<a.sum()<a.size):
                raise ValueError(f"Empty or all-white mask for {name}")
            image=source.convert("RGB")
            image.putalpha(alpha)
            image.save(ims/name)
            xy=np.rint(obs["xy"]).astype(int)
            x,y=xy.T
            inside=(x>=0)&(y>=0)&(x<image.width)&(y<image.height)
            valid[ident]=inside & a[y.clip(0,image.height-1),x.clip(0,image.width-1)]
    kept=set()
    with (src/"points3D.bin").open("rb") as fi,(dest/"points3D.bin").open("xb") as fo:
        fo.write(bytes(8))
        for _ in range(count(fi)):
            head=fi.read(43)
            track=np.frombuffer(fi.read(count(fi)*8),TRACK)
            good=np.array([valid[int(im)][int(i)] for im,i in track],dtype=bool)
            if good.sum()<2 or good.mean()<.85:
                continue
            kept.add(struct.unpack_from("<Q",head)[0])
            fo.write(head+struct.pack("<Q",good.sum())+track[good].tobytes())
        fo.seek(0)
        fo.write(struct.pack("<Q",len(kept)))
    if not kept:
        raise ValueError("No multi-view foreground seed tracks; inspect masks and poses")
    ids=np.array(list(kept),dtype=np.int64)
    with (dest/"images.bin").open("xb") as f:
        f.write(struct.pack("<Q",len(rows)))
        for ident,pose,cam,name,obs in rows:
            obs["point"][~valid[ident] | ~np.isin(obs["point"],ids)]=-1
            write_shot(f,ident,pose,cam,name,obs)
    shutil.copyfile(src/"cameras.bin",dest/"cameras.bin")
    return len(kept)


def rotation(q):
    w,x,y,z=np.array(q)/np.linalg.norm(q)
    return np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
        [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
        [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])


def quaternion(r):
    # Davenport matrix, equivalent to the COLMAP rotmat2qvec convention.
    a,b,c,d,e,f,g,h,i=r.ravel()
    k=np.array([[a-e-i,b+d,c+g,h-f],[b+d,e-a-i,f+h,c-g],
        [c+g,f+h,i-a-e,d-b],[h-f,c-g,d-b,a+e+i]])
    _,v=np.linalg.eigh(k)
    return v[[3,0,1,2],-1]
