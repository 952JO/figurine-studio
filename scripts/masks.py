"""Interpolate agent-traced, corresponding polygon vertices over an ordered capture."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from common import guard, project, safe_name


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("anchors",type=Path)
    ap.add_argument("--label",default="masks")
    a=ap.parse_args()
    p=project(a.project)
    frames=sorted((p/"images").glob("*.png"))
    anchors=json.loads(a.anchors.read_text(encoding="utf-8"))
    names=[f.name for f in frames]
    keys=sorted((names.index(k),np.asarray(v,dtype=float)) for k,v in anchors.items())
    if not keys or keys[0][0]!=0 or keys[-1][0]!=len(frames)-1 or len(frames)<2:
        raise ValueError("Trace first and last images and enough intermediate anchors")
    shape=keys[0][1].shape
    if len(shape)!=2 or shape[0]<3 or shape[1]!=2 or any(v.shape!=shape or not np.isfinite(v).all() or np.min(v)<0 or np.max(v)>1 for _,v in keys):
        raise ValueError("Each anchor needs matching ordered normalized [x,y] vertices")
    guard()
    out=p/safe_name(a.label)
    out.mkdir()
    for (left,v),(right,w) in zip(keys,keys[1:]):
        for idx in range(left if left==0 else left+1,right+1):
            with Image.open(frames[idx]) as im:
                if im.width<=1 or im.height<=1:
                    raise ValueError("Invalid image size")
                t=(idx-left)/(right-left)
                xy=np.rint(((1-t)*v+t*w)*[im.width-1,im.height-1]).astype(int)
                mask=Image.new("L",im.size)
                ImageDraw.Draw(mask).polygon([tuple(row) for row in xy],fill=255)
                mask.save(out/frames[idx].name)
    print(out)


if __name__=="__main__":
    main()
