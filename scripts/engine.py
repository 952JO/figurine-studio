"""Install the pinned upstream standalone ZIP into a workspace."""
import hashlib
import os
from pathlib import Path
import platform
import shutil
import stat
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

VERSION = "2026.11.27"
BUILDS = {
    "Windows": ("windows", "0b728d3dcb50a1f1569dd2b64d5de18ffcf3905932908d52a4b723cdd5b54236"),
    "Linux": ("ubuntu", "83c15a7e660f583a017f7203f1ae9a1368130f0b807c3764db0bcb7afe74e348"),
}


def install_engine(root):
    system = platform.system()
    if system not in BUILDS or platform.machine().lower() not in ("x86_64","amd64"):
        raise SystemExit("For this platform install the official Vulkan build and pass --spirula PATH.")
    tag, expected = BUILDS[system]
    name = "spirula.exe" if system=="Windows" else "spirula"
    parent = root/"runtime/engines"
    parent.mkdir(parents=True,exist_ok=True)
    dest = parent/f"spirula-{VERSION}-{tag}"
    def executable(folder):
        matches = [p for p in folder.rglob(name) if p.is_file()]
        if len(matches)!=1:
            raise ValueError("Expected exactly one Spirula CLI in the distribution")
        return matches[0]
    if dest.is_dir():
        return executable(dest)
    asset = f"spirula-{VERSION}-{tag}-vulkan-x86_64.zip"
    url = f"https://github.com/harry7557558/spirula-studio/releases/download/v{VERSION}/{asset}"
    with tempfile.TemporaryDirectory(dir=parent) as stage:
        pkg=Path(stage)/asset
        digest=hashlib.sha256()
        with urlopen(url,timeout=90) as src, pkg.open("xb") as f:
            while block:=src.read(1024*1024):
                digest.update(block)
                f.write(block)
        if digest.hexdigest()!=expected:
            raise ValueError("Spirula release checksum mismatch; installation stopped")
        tree=Path(stage)/"unpacked"
        tree.mkdir()
        with ZipFile(pkg) as archive:
            for item in archive.infolist():
                path=(tree/item.filename).resolve()
                if not path.is_relative_to(tree) or stat.S_ISLNK(item.external_attr>>16):
                    raise ValueError("Unexpected ZIP entry; use a manually verified upstream installation")
                archive.extract(item,tree)
                if os.name!="nt" and not item.is_dir() and (item.external_attr>>16)&0o111:
                    path.chmod(0o755)
        cli=executable(tree)
        rel=cli.relative_to(tree)
        if os.name!="nt":
            cli.chmod(0o755)
        tree.rename(dest)
    return dest/rel
