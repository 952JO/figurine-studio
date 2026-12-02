import argparse
import json
import math
import os
import re
import struct
import subprocess as sp
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from common import DEVICE, ENV, EXE, GIB, ROOT, dump, execute, guard, project, safe_name, validate_ply
from devices import available_gpus, choose_gpu
from settings import renderer
from colmap_io import mask_dataset, shots


def doctor():
    import shutil
    guard()
    for tool in [EXE, "ffmpeg", "ffprobe"]:
        if not shutil.which(str(tool)):
            raise SystemExit(f"Missing {tool}. Install it and see README for setup.")
        print(sp.check_output([str(tool),"--version" if tool==EXE else "-version"],env=ENV,cwd=ROOT).decode("utf-8","replace").splitlines()[0])
    print("Workspace",ROOT,"free GiB",round(shutil.disk_usage(ROOT).free/GIB,2))
    print("Preview renderer:", renderer(ROOT) if renderer(ROOT).is_file() else "missing; run setup_studio.py --build-renderer")
    devices,table=available_gpus(EXE,ENV,ROOT)
    print(table)
    print("Training GPU:",choose_gpu(devices,DEVICE))


def prepare(a,p):
    src=a.source.resolve(strict=True)
    guard(3*GIB)
    p.mkdir()
    logs=p/"logs"
    logs.mkdir()
    ims=p/"images"
    ims.mkdir()
    mapping={}
    if src.is_dir():
        if a.start or a.duration is not None:
            raise ValueError("start/duration apply to video")
        files=sorted((q for q in src.iterdir() if q.suffix.lower() in {".jpg",".jpeg",".png",".bmp",".tif",".tiff",".webp"} and q.is_file()),
                     key=lambda q:[(0,int(v)) if v.isdigit() else (1,v.casefold()) for v in re.split(r"(\d+)",q.name)])
        if len(files)<3:
            raise ValueError("Need multiple distinct photos")
        for i,k in enumerate(np.linspace(0,len(files)-1,min(len(files),a.views)).round().astype(int)):
            guard()
            name=f"frame-{i+1:04}.png"
            with Image.open(files[k]) as im:
                img=ImageOps.exif_transpose(im).convert("RGB")
                img.thumbnail((a.edge,a.edge),Image.Resampling.LANCZOS)
                img.save(ims/name)
            mapping[name]=str(files[k])
    else:
        meta=json.loads(sp.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries",
            "format=duration:stream=avg_frame_rate","-of","json",str(src)],env=ENV))
        from fractions import Fraction
        duration=float(meta["format"]["duration"])-a.start
        if a.duration is not None:
            duration=min(duration,a.duration)
        if not math.isfinite(duration) or duration<=0:
            raise ValueError("Empty input interval")
        fps=min(float(Fraction(meta["streams"][0]["avg_frame_rate"])),a.views/duration)
        vf=f"fps={fps:.9f},scale=w='min({a.edge},iw)':h='min({a.edge},ih)':force_original_aspect_ratio=decrease,setsar=1"
        execute(["ffmpeg","-nostdin","-n","-v","warning","-ss",a.start,"-i",src,"-t",duration,"-map","0:v:0","-an",
                "-vf",vf,"-frames:v",a.views,ims/"frame-%04d.png"],p,logs/"frames.log")
    imgs=sorted(ims.glob("*.png"))
    if len(imgs)<3:
        raise ValueError("Too few usable frames")
    indices=np.unique(np.linspace(0,len(imgs)-1,min(16,len(imgs))).round().astype(int))
    sheet=Image.new("RGB",(4*240,math.ceil(len(indices)/4)*178),"#38414a")
    draw=ImageDraw.Draw(sheet)
    for j,k in enumerate(indices):
        with Image.open(imgs[k]) as im:
            im.thumbnail((240,151))
            x,y=j%4*240,j//4*178
            sheet.paste(im,(x,y))
            draw.text((x+6,y+152),imgs[k].stem,fill="white")
    sheet.save(p/"contact.jpg",quality=92)
    dump(p/"source.json",dict(source=src,photo_mapping=mapping,frames=len(imgs),start=a.start,duration=a.duration,edge=a.edge))
    print(p/"contact.jpg")


def sfm(a,p):
    meta=json.loads((p/"source.json").read_text(encoding="utf-8"))
    out=p/"reconstruction"
    out.mkdir()
    seq=["--pairs","sequential","--sequence","."] if a.sequence or Path(meta["source"]).is_file() else ["--pairs","exhaustive"]
    execute([EXE,"sfm","auto",p/"images","-o",out,"--features","sift","--quality","medium",*seq],p,p/"logs/sfm.log")
    components={}
    for d in sorted((out/"sparse").iterdir()):
        if (d/"images.bin").exists():
            components[d.name]=dict(registered=len(list(shots(d))),
                points=struct.unpack("<Q",(d/"points3D.bin").read_bytes()[:8])[0])
    dump(p/"sfm.json",dict(input=meta["frames"],components=components))
    print(components)
    if not components.get("0",{}).get("points"):
        raise ValueError("No sparse model")


def train(a,p):
    from contextlib import ExitStack
    gpu=choose_gpu(available_gpus(EXE,ENV,ROOT)[0],DEVICE)
    name=safe_name(a.run)
    if not (p/"sfm.json").exists():
        raise ValueError("Reconstruction report required")
    mode="3dgs"
    opts=["--image-dir","images","--colmap-recon-dir","reconstruction/sparse/0"]
    data=p
    log=p/"logs"/(name+".train.log")
    out=p/"training"/name
    if log.exists() or out.exists():
        raise FileExistsError("Use a new run name to preserve all earlier artifacts")
    guard(3*GIB)
    with ExitStack() as stack:
        lock=stack.enter_context((ROOT/"caches/tmp/figurine-studio-training.lock").open("a+b"))
        lock.seek(0)
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX | fcntl.LOCK_NB)
        if a.masks:
            data=p/("masked-"+name)
            data.mkdir()
            seeds=mask_dataset(p,a.masks,data)
            dump(data/"foreground.json",dict(masks=a.masks.resolve(),seeds=seeds))
        if a.masks:
            mode="centered-object"
            opts=["--mask-mode","segment","--background-mode","black","--preserve-background","0",
                "--alpha-loss-weight-under","0.7","--use-bilateral-grid","0","--use-ppisp","0","--calib-correction","off"]
        cap=a.cap or (100000 if mode=="centered-object" else 200000)
        execute([EXE,"train",mode,"--data",data,"--data-format","colmap",*opts,"--device",gpu,
            "--num-iterations",a.steps,"--cap-max",cap,"--max-resolution",a.edge,
            "--steps-per-save",min(2000,a.steps),"--save-only-latest-checkpoint","1","--save-full-checkpoint","1",
            "--eval-mode","interval","--eval-interval","8","--save-eval-images","1","--eval-lpips","0",
            "--log-performance","1","--disable-viewer","1","--keep-viewer-alive","0",
            "--output-dir-prefix",out.parent,"--output-dir-name",name],p,log,monitor=True)
    evidence=json.loads((out/"run.json").read_text())
    if not (evidence["device"]==gpu and evidence["backend"].lower()=="vulkan" and evidence["status"]=="completed" and
            evidence["final_step"]==a.steps and evidence["final_checkpoint"] and (out/(name+".tar")).stat().st_size):
        raise RuntimeError(f"Unexpected run evidence in {out}")
    check=validate_ply(out/(name+".ply"))
    if a.masks:
        alpha=re.search(r"Alpha channel used as the mask \((\d+) of (\d+) images\)",log.read_text(encoding="utf-8",errors="replace"))
        if not alpha or alpha[1]!=alpha[2] or int(alpha[1])==0:
            raise RuntimeError(f"Not all training views have confirmed alpha. See {log}")
    dump(out/"ply-check.json",check)
    print(json.dumps(check))


def main():
    cli=argparse.ArgumentParser()
    subs=cli.add_subparsers(dest="action",required=True)
    subs.add_parser("doctor")
    prep=subs.add_parser("prepare")
    prep.add_argument("project")
    prep.add_argument("source",type=Path)
    prep.add_argument("--views",type=int,default=60)
    prep.add_argument("--edge",type=int,default=1280)
    prep.add_argument("--start",type=float,default=0)
    prep.add_argument("--duration",type=float)
    sf=subs.add_parser("sfm")
    sf.add_argument("project")
    sf.add_argument("--sequence",action="store_true")
    tr=subs.add_parser("train")
    tr.add_argument("project")
    tr.add_argument("run")
    tr.add_argument("--steps",type=int,default=12000)
    tr.add_argument("--cap",type=int)
    tr.add_argument("--edge",type=int,default=1280)
    tr.add_argument("--masks",type=Path)
    ck=subs.add_parser("check")
    ck.add_argument("ply",type=Path)
    a=cli.parse_args()
    if a.action=="doctor":
        return doctor()
    if a.action=="check":
        return print(json.dumps(validate_ply(a.ply)))
    for key in ("steps","cap","edge","duration"):
        val=getattr(a,key,None)
        if val is not None and (not math.isfinite(val) or val<=0):
            cli.error(f"Invalid {key}")
    if a.action=="prepare" and (a.views<3 or a.start<0):
        cli.error("Invalid view count or start")
    {"prepare":prepare,"sfm":sfm,"train":train}[a.action](a,project(a.project))


if __name__=="__main__":
    main()
