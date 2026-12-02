import argparse
import json
import subprocess as sp
from pathlib import Path

import numpy as np
from PIL import Image

from common import ENV, HERE, dump, guard, project, safe_name, validate_ply
from settings import renderer
from common import ROOT
from colmap_io import rotation, shots


def splats(path):
    with path.open("rb") as f:
        while (line:=f.readline(2048)) and line.strip()!=b"end_header":
            pass
        return np.fromfile(f,"<f4").reshape(-1,62)


def unit(x):
    n=np.linalg.norm(x)
    if n<1e-8:
        raise ValueError("Indeterminate camera axis; specify --up or a different target")
    return x/n


def poses(sparse,xyz,a):
    sampled=xyz[::max(1,len(xyz)//100000)]
    lo,hi=np.percentile(sampled,[.5,99.5],axis=0)
    center=np.array(a.target) if a.target else (lo+hi)*.5
    if not (sparse/"images.bin").is_file() and (a.up is None or a.degrees is None):
        raise ValueError("Missing COLMAP poses; a standalone PLY needs --up X Y Z and --degrees")
    rows=sorted(shots(sparse),key=lambda s:s[3]) if (sparse/"images.bin").is_file() else []
    rs=[rotation(pose[:4]) for _,pose,_,_,_ in rows]
    centers=np.array([-r.T@pose[4:] for r,(_,pose,_,_,_) in zip(rs,rows)])
    up=unit(np.array(a.up) if a.up else -np.mean([r[1] for r in rs],axis=0))
    first=centers[0]-center if rows else np.eye(3)[np.argmin(np.abs(up))]
    front=unit(first-up*(up@first))
    right=unit(np.cross(up,front))
    span=a.degrees
    if span is None:
        dc=centers-center
        az=np.unwrap(np.arctan2(dc@right,dc@front))
        span=float(np.rad2deg(az[-1]-az[0]))
    elev=np.deg2rad(a.elevation)
    dist=a.distance or np.linalg.norm(hi-lo)*1.75
    if dist<=0:
        raise ValueError("Invalid orbit radius")
    for angle in np.linspace(a.start,a.start+span,a.frames,endpoint=abs(span)<359.99):
        theta=np.deg2rad(angle)
        direction=np.cos(elev)*(np.cos(theta)*front+np.sin(theta)*right)+np.sin(elev)*up
        fwd=-unit(direction)
        x=unit(np.cross(fwd,up))
        yield np.stack([x,np.cross(fwd,x),fwd]),center+direction*dist


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("project")
    cli.add_argument("label")
    cli.add_argument("ply",type=Path)
    cli.add_argument("--sparse",type=Path)
    cli.add_argument("--frames",type=int,default=120)
    cli.add_argument("--start",type=float,default=0)
    cli.add_argument("--degrees",type=float)
    cli.add_argument("--elevation",type=float,default=12)
    cli.add_argument("--target",type=float,nargs=3)
    cli.add_argument("--up",type=float,nargs=3)
    cli.add_argument("--distance",type=float)
    a=cli.parse_args()
    if not 1<=a.frames<=720 or abs(a.elevation)>=89:
        cli.error("Use 1..720 frames and a non-polar elevation")
    p=project(a.project)
    guard()
    path=a.ply.resolve(strict=True)
    check=validate_ply(path)
    provenance=path.parent/"provenance.json"
    config=path.parent/"config.json"
    if a.sparse:
        sparse=a.sparse.resolve(strict=True)
    elif provenance.is_file():
        info=json.loads(provenance.read_text(encoding="utf-8"))
        if info["output"]["sha256"]!=check["sha256"]:
            raise ValueError("PLY does not match its provenance record")
        sparse=Path(info["dataset"])/"sparse/0"
    elif config.is_file() and (path.parent/"run.json").is_file():
        info=json.loads(config.read_text(encoding="utf-8"))
        sparse=Path(info["data"])/(info.get("colmap_recon_dir") or "sparse/0")
    elif path.is_relative_to(p):
        sparse=p/"reconstruction/sparse/0"
    elif a.up is not None and a.degrees is not None:
        sparse=p/"standalone-no-poses"
    else:
        raise ValueError("External PLY needs --sparse from its reconstruction or --up and --degrees")
    if not renderer(ROOT).is_file():
        cli.error("Run setup_studio.py --build-renderer before preview")
    out=p/"preview"/safe_name(a.label)
    out.mkdir(parents=True)
    w,h=800,576
    focal=840
    cams=list(poses(sparse,splats(path)[:,:3],a))
    cal=[focal,focal,w/2,h/2,0,0,0,0]
    with (out/"cameras.txt").open("x") as f:
        print(w,h,len(cams),*cal,file=f)
        for r,c in cams:
            print(*r.ravel(),*c,file=f)
    dump(out/"poses.json",dict(ply_sha256=check["sha256"],sparse=sparse,width=w,height=h,intrinsics=cal,
        cameras=[dict(R=r.tolist(),C=c.tolist()) for r,c in cams]))
    writer=None
    raster=sp.Popen([str(renderer(ROOT)),str(path),str(out/"cameras.txt")],stdout=sp.PIPE,env=ENV)
    try:
        if len(cams)>1:
            writer=sp.Popen(["ffmpeg","-nostdin","-n","-v","error","-f","rawvideo","-pix_fmt","rgb24",
                "-s",f"{w}x{h}","-framerate","24","-i","pipe:0","-c:v","libx264","-crf","16",
                "-pix_fmt","yuv420p","-movflags","+faststart",str(out/"orbit.mp4")],stdin=sp.PIPE,env=ENV)
        for i in range(len(cams)):
            if i%24==0:
                guard()
            pixels=raster.stdout.read(w*h*4)
            im=Image.frombytes("RGBA",(w,h),pixels)
            if i in {0,len(cams)//2,len(cams)-1}:
                im.save(out/f"view-{i:03}.png")
            if writer:
                bg=Image.new("RGBA",(w,h),(64,75,86,255))
                writer.stdin.write(Image.alpha_composite(bg,im).convert("RGB").tobytes())
        if writer:
            writer.stdin.close()
            if writer.wait():
                raise RuntimeError("ffmpeg encoding failed")
        if raster.wait():
            raise RuntimeError("Gaussian rasterizer failed")
    finally:
        for proc in (raster,writer):
            if proc and proc.poll() is None:
                proc.kill()
                proc.wait()
    print(out)


if __name__=="__main__":
    main()
