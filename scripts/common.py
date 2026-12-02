import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np

from settings import environment, layout, settings

ROOT, EXE, DEVICE, RESERVE_GIB = settings()
HERE = Path(__file__).resolve().parent
ENV = environment(ROOT)
GIB = 2**30


def safe_name(value):
    if not re.fullmatch(r"[\w-]{1,72}", value) or Path(value).is_reserved():
        raise ValueError("Use a short project or run name containing letters, numbers, _ or -")
    return value


def project(name):
    base = (ROOT/"projects").resolve()
    p = (base/safe_name(name)).resolve()
    if p.parent != base:
        raise ValueError("Project must be directly under the workspace projects directory")
    return p


def guard(expected=GIB):
    layout(ROOT)
    free = shutil.disk_usage(ROOT).free
    if free < RESERVE_GIB*GIB + expected:
        raise RuntimeError(f"{ROOT}: {RESERVE_GIB} GiB reserve plus operation budget unavailable")
    return free


def dump(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, indent=2, ensure_ascii=False, default=str)


def execute(cmd, cwd, log, monitor=False):
    cmd = list(map(str, cmd))
    before = guard()
    start = time.monotonic()
    with log.open("xb") as file:
        with subprocess.Popen(cmd, cwd=cwd, env=ENV, stdout=file, stderr=subprocess.STDOUT) as proc:
            observer = None
            stream = None
            try:
                if monitor and os.name=="nt" and shutil.which("powershell.exe"):
                    stream = log.with_suffix(".monitor.log").open("xb")
                    observer = subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File",str(HERE/"monitor.ps1"),"-TrainingPid",str(proc.pid),"-CsvPath",
                        str(log.with_suffix(".resources.csv"))],env=ENV,stdout=stream,stderr=subprocess.STDOUT)
                while proc.poll() is None:
                    guard(256*2**20)
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                if observer:
                    try:
                        observer.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        observer.kill()
                        observer.wait()
                if stream:
                    stream.close()
                dump(log.with_suffix(".json"),dict(argv=cmd,pid=proc.pid,exit=proc.returncode,
                    seconds=round(time.monotonic()-start,3),free_before=before,free_after=shutil.disk_usage(ROOT).free))
            if proc.returncode:
                raise RuntimeError(f"Exit {proc.returncode}. See {log}")


def validate_ply(path):
    expected = ["x","y","z","nx","ny","nz",*[f"f_dc_{i}" for i in range(3)],
        *[f"f_rest_{i}" for i in range(45)],"opacity",*[f"scale_{i}" for i in range(3)],
        *[f"rot_{i}" for i in range(4)]]
    digest = hashlib.sha256()
    with path.open("rb") as f:
        header = []
        for _ in range(256):
            line = f.readline(1024)
            digest.update(line)
            header.append(line.decode("ascii").strip())
            if header[-1]=="end_header":
                break
        if header[:2]!=["ply","format binary_little_endian 1.0"] or header[-1]!="end_header":
            raise ValueError("Unsupported PLY header")
        elements = [x.split() for x in header if x.startswith("element ")]
        fields = [x.split()[1:] for x in header if x.startswith("property ")]
        if len(elements)!=1 or elements[0][1]!="vertex" or fields != [["float",k] for k in expected]:
            raise ValueError("Preview requires the Spirula SH3 binary Gaussian layout")
        n = int(elements[0][2])
        if n<=0 or path.stat().st_size-f.tell()!=248*n:
            raise ValueError("PLY count or payload length mismatch")
        while block := f.read(248*8192):
            a=np.frombuffer(block,"<f4").reshape(-1,62)
            if not np.isfinite(a).all() or np.any(abs(np.linalg.norm(a[:,58:],axis=1)-1)>.02):
                raise ValueError("Invalid splat attributes")
            digest.update(block)
    return dict(path=str(path),gaussians=n,bytes=path.stat().st_size,sha256=digest.hexdigest())
