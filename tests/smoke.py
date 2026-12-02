"""Offline packaging test: validate a small SH3 file and render it from an external path."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[1]


def run(*args,success=True):
    p=subprocess.run([sys.executable,"-B",str(REPO/"run.py"),*map(str,args)],cwd=REPO,capture_output=True)
    if (p.returncode==0)!=success:
        raise RuntimeError(p.stdout.decode(errors="replace")+p.stderr.decode(errors="replace"))
    return p.stdout


def main():
    sys.path.insert(0,str(REPO/"scripts"))
    from settings import settings, venv_python
    root=settings()[0]
    with tempfile.TemporaryDirectory(dir=root/"caches/tmp",prefix="scan fixture ") as temp:
        p=Path(temp)/"可用模型.ply"
        fields=["x","y","z","nx","ny","nz",*[f"f_dc_{i}" for i in range(3)],
            *[f"f_rest_{i}" for i in range(45)],"opacity",*[f"scale_{i}" for i in range(3)],*[f"rot_{i}" for i in range(4)]]
        header=["ply","format binary_little_endian 1.0","element vertex 2",*["property float "+n for n in fields],"end_header"]
        vals=[0.0]*62
        vals[6:9]=[1.5,-1,-1]
        vals[54:59]=[4,-3.1,-3.1,-3.1,1]
        with p.open("wb") as f:
            f.write(("\n".join(header)+"\n").encode())
            for x in [-.09,.09]:
                vals[1]=x
                f.write(struct.pack("<62f",*vals))
        assert json.loads(run("studio","check",p))["gaussians"]==2
        name="ci-"+os.urandom(5).hex()
        run("preview",name,"render",p,"--frames",1,"--up",0,0,1,"--degrees",360,"--distance",1)
        image=root/"projects"/name/"preview/render/view-000.png"
        interpreter=venv_python(root)
        subprocess.run([str(interpreter) if interpreter.is_file() else sys.executable,"-c",
            "from PIL import Image; import sys; a=Image.open(sys.argv[1]).getchannel('A'); assert a.size==(800,576) and a.getextrema()[0]==0 and a.getextrema()[1]>200",str(image)],check=True)
        with p.open("ab") as f:
            f.write(b"x")
        run("studio","check",p,success=False)
    print("Offline Gaussian validation and rendering passed.")


if __name__=="__main__":
    main()
