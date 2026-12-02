"""Configure a checkout and optionally provision its private Python environment and renderer."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent/"scripts"))
from settings import CONFIG, SKILL, environment, layout, renderer, settings, venv_python


def cmake_path(explicit):
    if explicit:
        return explicit
    found=shutil.which("cmake")
    if found:
        return found
    if os.name=="nt":
        where=Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))/"Microsoft Visual Studio/Installer/vswhere.exe"
        if where.is_file():
            files=subprocess.check_output([str(where),"-latest","-products","*","-find",
                "Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe"],encoding="utf-8",errors="replace").splitlines()
            if files:
                return files[0]
    raise SystemExit("Install CMake with a C++17 toolchain, add it to PATH, or pass --cmake PATH.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,help="Workspace for projects, dependencies and caches")
    parser.add_argument("--spirula",help="Path or command name of the Spirula Vulkan CLI")
    parser.add_argument("--fetch-engine",action="store_true",help="Fetch the checksum-pinned official Windows/Ubuntu x64 Vulkan release")
    parser.add_argument("--device",help="Exact hardware device name from studio doctor")
    parser.add_argument("--reserve-gib",type=float,help="Free space to keep on the workspace volume")
    parser.add_argument("--install-python",action="store_true",help="Create workspace venv and install requirements")
    parser.add_argument("--build-renderer",action="store_true",help="Build the optional offline preview renderer")
    parser.add_argument("--cmake",help="CMake executable")
    args=parser.parse_args()
    if args.fetch_engine and args.spirula:
        parser.error("Choose --fetch-engine or --spirula PATH")
    if sys.version_info<(3,10):
        parser.error("Python 3.10 or newer is required")
    root,exe,device,reserve=settings()
    if args.root:
        root=args.root.expanduser().resolve()
    if args.spirula:
        exe=shutil.which(args.spirula) or str(Path(args.spirula).expanduser().resolve(strict=True))
    if args.device is not None:
        device=args.device
    if args.reserve_gib is not None:
        reserve=args.reserve_gib
    import math
    if not math.isfinite(reserve) or reserve<0:
        parser.error("Invalid disk reserve")
    layout(root)
    if shutil.disk_usage(root).free < (reserve+1)*2**30:
        parser.error("Workspace volume lacks the selected reserve plus 1 GiB of working space")
    env=environment(root)
    if args.fetch_engine:
        from engine import install_engine
        exe=str(install_engine(root))
    if args.install_python:
        python=venv_python(root)
        if not python.is_file():
            subprocess.run([sys.executable,"-m","venv",str(python.parent.parent)],env=env,check=True)
        subprocess.run([str(python),"-m","pip","install","-r",str(SKILL/"requirements.txt")],env=env,check=True)
    if args.build_renderer:
        cmake=cmake_path(args.cmake)
        build=root/"runtime/build"
        for argv in (["-S",SKILL,"-B",build,"-DCMAKE_BUILD_TYPE=Release"],
                     ["--build",build,"--config","Release"],
                     ["--install",build,"--config","Release","--prefix",root/"runtime"]):
            subprocess.run([cmake,*map(str,argv)],env=env,check=True)
        if not renderer(root).is_file():
            raise RuntimeError("Renderer installation did not produce the expected executable")
    cfg=dict(root=str(root),spirula=exe,device=device,reserve_gib=str(reserve))
    with tempfile.NamedTemporaryFile("w",dir=CONFIG.parent,delete=False,encoding="utf-8") as f:
        json.dump(cfg,f,indent=2,ensure_ascii=False)
    os.replace(f.name,CONFIG)
    print(f"Configured {root}. Next: python run.py studio doctor")


if __name__=="__main__":
    main()
