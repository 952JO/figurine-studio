"""Publish a masked Gaussian model, or add a separately identified hypothetical surface."""
import argparse
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from colmap_io import count, rotation, shots
from common import dump, guard, project, safe_name, validate_ply
from preview import splats


def views(data):
    sparse=data/"sparse/0"
    cameras={}
    with (sparse/"cameras.bin").open("rb") as f:
        for _ in range(count(f)):
            ident,model,w,h=struct.unpack("<iiQQ",f.read(24))
            if model!=4:
                raise ValueError("Surface fusion currently requires COLMAP OPENCV cameras")
            cameras[ident]=struct.unpack("<8d",f.read(64))
    output=[]
    for _,pose,cam,name,_ in sorted(shots(sparse),key=lambda row:row[3]):
        with Image.open(data/"images"/name) as im:
            alpha=im.getchannel("A").resize((max(1,im.width//2),max(1,im.height//2)),Image.Resampling.BILINEAR)
            factor=np.array(alpha.size)/im.size
            mask=np.asarray(alpha.filter(ImageFilter.MaxFilter(3)))>96
        if not mask.any() or mask.all():
            raise ValueError(f"Invalid foreground in {name}")
        R=rotation(pose[:4])
        output.append((R,-R.T@pose[4:],cameras[cam],mask,factor))
    return output


def project_pixels(pts,R,C,cal):
    x,y,z=((pts-C)@R.T).T
    u=x/np.maximum(z,1e-7);v=y/np.maximum(z,1e-7)
    u=u.clip(-4,4);v=v.clip(-4,4)
    fx,fy,cx,cy,k1,k2,p1,p2=cal
    r=u*u+v*v
    k=1+k1*r+k2*r*r
    return fx*(k*u+2*p1*u*v+p2*(r+2*u*u))+cx,fy*(k*v+p1*(r+2*v*v)+2*p2*u*v)+cy,z


def support(pts,cameras):
    votes=np.zeros(len(pts),np.float32)
    for R,C,cal,m,fac in cameras:
        x,y,z=project_pixels(pts,R,C,cal)
        ix=np.rint(x*fac[0]).astype(int);iy=np.rint(y*fac[1]).astype(int)
        h,w=m.shape
        votes+=(z>0)&(ix>=0)&(ix<w)&(iy>=0)&(iy<h)&m[iy.clip(0,h-1),ix.clip(0,w-1)]
    return votes/len(cameras)


def hull(points,cameras):
    lo,hi=np.percentile(points,[.2,99.8],axis=0)
    edge=float(np.max(hi-lo))
    if edge<=0:
        raise ValueError("Degenerate object")
    step=edge/125
    axes=[np.arange(a-.09*edge,b+.09*edge,step) for a,b in zip(lo,hi)]
    vol=np.empty(tuple(map(len,axes)),np.float32)
    for i in range(0,len(axes[0]),4):
        grid=np.stack(np.meshgrid(axes[0][i:i+4],axes[1],axes[2],indexing="ij"),axis=-1)
        vol[i:i+4]=support(grid.reshape(-1,3),cameras).reshape(grid.shape[:-1])
    vol=np.clip((vol-.90)*20+.5,0,1)
    for axis in range(3):
        idx=[slice(None)]*3
        for k in (0,-1):
            idx[axis]=k;vol[tuple(idx)]=0
    for _ in range(5):
        for axis in range(3):
            vol=(np.roll(vol,1,axis)+2*vol+np.roll(vol,-1,axis))*.25
    grad=np.stack(np.gradient(vol),axis=-1)
    points=[];normals=[]
    for axis in range(3):
        neigh=np.roll(vol,-1,axis)
        ix=np.array(np.nonzero((vol>.5)!=(neigh>.5))).T
        key=tuple(ix.T)
        offset=(.5-vol[key])/(neigh[key]-vol[key])
        loc=ix.astype(float);loc[:,axis]+=offset
        points.append(np.array([x[0] for x in axes])+loc*step)
        ns=-grad[key]
        normals.append(ns/np.maximum(np.linalg.norm(ns,axis=1,keepdims=True),1e-9))
    return np.concatenate(points),np.concatenate(normals),step


def smooth(x):
    x=np.clip(x,0,1)
    return x*x*(3-2*x)


def synthetic(records,cameras,guide_dir,reference,sha):
    with (guide_dir/"poses.json").open(encoding="utf-8") as f:
        meta=json.load(f)
    if len(meta["cameras"])!=1 or meta["ply_sha256"]!=sha:
        raise ValueError("Use a single-frame guide rendered from this input PLY")
    guide=Image.open(guide_dir/"view-000.png").convert("RGBA")
    with Image.open(reference) as source:
        if "A" not in source.getbands():
            raise ValueError("Synthetic reference needs a transparent alpha channel")
        im=source.convert("RGBA")
    def bbox(im):
        box=im.getchannel("A").point(lambda v:255 if v>127 else 0).getbbox()
        if box is None:
            raise ValueError("Empty reference or camera guide")
        return box
    box=bbox(guide)
    fit=Image.new("RGBA",guide.size)
    fit.paste(im.crop(bbox(im)).resize((box[2]-box[0],box[3]-box[1]),Image.Resampling.LANCZOS),box[:2])
    color=np.asarray(fit)
    mask=color[:,:,3]>127
    gm=np.asarray(guide)[:,:,3]>127
    iou=(mask&gm).sum()/(mask|gm).sum()
    if iou<.80:
        raise ValueError(f"Generated silhouette mismatch ({iou:.3f}); align or regenerate the guide")
    points,ns,step=hull(records[:,:3],cameras)
    cam=meta["cameras"][0];R=np.array(cam["R"]);C=np.array(cam["C"])
    x,y,z=project_pixels(points,R,C,meta["intrinsics"])
    h,w=mask.shape
    ix=np.rint(x).astype(int).clip(0,w-1);iy=np.rint(y).astype(int).clip(0,h-1)
    # Coarse z-buffer keeps paint on the camera-facing surface.
    dep=np.full((1+(h-1)//8,1+(w-1)//8),np.inf)
    np.minimum.at(dep,(iy//8,ix//8),z)
    visible=(z>0)&(x>=0)&(x<w)&(y>=0)&(y<h)&(z<dep[iy//8,ix//8]+5*step)
    center=np.median(records[:,:3],axis=0)
    aim=C-center;aim/=np.linalg.norm(aim)
    def sector(p):
        rel=p-center
        return smooth(((rel@aim)/np.maximum(np.linalg.norm(rel,axis=1),1e-9)-.15)/.55)
    # Only alter a cap on the reference side, feathering its junction to the observed surface.
    weights=sector(points)*smooth(((ns@aim)+.04)/.45)*visible*mask[iy,ix]
    take=weights>.025
    if take.sum()<100:
        raise ValueError("Reference offers insufficient visible coverage")
    patch=np.zeros((take.sum(),62),np.float32)
    patch[:,:3]=points[take]
    patch[:,6:9]=(color[iy[take],ix[take],:3]/255-.5)/.28209479
    patch[:,55:58]=np.log([step,step,.33*step])
    n=ns[take]
    q=np.column_stack([1+n[:,2],-n[:,1],n[:,0],np.zeros(len(n))])
    q[np.linalg.norm(q,axis=1)<1e-6]=[0,1,0,0]
    patch[:,58:62]=q/np.linalg.norm(q,axis=1,keepdims=True)
    alpha=.92*weights[take];patch[:,54]=np.log(alpha/(1-alpha))
    # Only attenuate originals for pixels actually covered by the synthetic patch.
    coverage=np.zeros(mask.shape,np.uint8)
    np.maximum.at(coverage,(iy[take],ix[take]),np.uint8(255*weights[take]))
    coverage=np.asarray(Image.fromarray(coverage).filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(2)))/255
    u,v,depth=project_pixels(records[:,:3],R,C,meta["intrinsics"])
    valid=(depth>0)&(u>=0)&(u<w)&(v>=0)&(v<h)
    mix=coverage[v.round().astype(int).clip(0,h-1),u.round().astype(int).clip(0,w-1)]*sector(records[:,:3])*valid
    alpha=(1-mix)/(1+np.exp(-records[:,54].clip(-25,25)))
    old=records[alpha>.003].copy()
    aa=alpha[alpha>.003].clip(1e-6,.999999)
    old[:,54]=np.log(aa/(1-aa))
    return np.vstack([old,patch]),dict(synthetic_splats=len(patch),retained=len(old),silhouette_iou=iou,
        reference=str(reference.resolve()),guide=str(guide_dir.resolve()),source="AI appearance and silhouette hull approximation")


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("project")
    cli.add_argument("label")
    cli.add_argument("ply",type=Path)
    cli.add_argument("--dataset",required=True,type=Path)
    cli.add_argument("--guide",type=Path)
    cli.add_argument("--reference",type=Path)
    a=cli.parse_args()
    if bool(a.guide)!=bool(a.reference):
        cli.error("Supply both guide and AI reference for completion")
    p=project(a.project)
    guard()
    result=validate_ply(a.ply)
    records=splats(a.ply)
    cameras=views(a.dataset)
    train=[v for i,v in enumerate(cameras) if i%8!=0]
    support_mask=support(records[:,:3],train)>=.85
    records=records[support_mask]
    if len(records)<100:
        raise ValueError("Insufficient foreground support; check masks and the PLY coordinate system")
    # Foreground centers can still carry very broad background splats. Scale the cutoff to the object.
    low,high=np.percentile(records[:,:3],[.5,99.5],axis=0)
    max_axis=.12*np.max(high-low)
    supported=len(records)
    records=records[records[:,55:58].max(axis=1)<np.log(max_axis)]
    if len(records)<100:
        raise ValueError("Too few foreground splats after scale filtering; inspect the source model")
    notes=dict(input=result,dataset=str(a.dataset.resolve()),supported=supported,removed_large=supported-len(records),
        maximum_axis=max_axis,synthetic_splats=0)
    if a.guide:
        records,details=synthetic(records,train,a.guide,a.reference,result["sha256"])
        notes.update(details)
    out=p/"model"/safe_name(a.label)
    out.mkdir(parents=True)
    dest=out/(a.label+".ply")
    with a.ply.open("rb") as src,dest.open("xb") as f:
        for line in src:
            if line.startswith(b"element vertex "):
                line=f"element vertex {len(records)}\n".encode()
            f.write(line)
            if line.strip()==b"end_header":
                break
        records.astype("<f4").tofile(f)
    notes["output"]=validate_ply(dest)
    dump(out/"provenance.json",notes)
    print(dest)


if __name__=="__main__":
    main()
