"""Portable settings shared by setup and worker processes. Uses only the standard library."""
import json
import math
import os
from pathlib import Path
import shutil
import sys

SKILL = Path(__file__).resolve().parents[1]
CONFIG = SKILL / "config.local.json"


def settings():
    saved = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.is_file() else {}
    def option(key, default=""):
        return os.environ.get("FIGURINE_" + key.upper()) or saved.get(key) or default
    root = Path(option("root", Path.home() / "FigurineStudio")).expanduser().resolve()
    exe = option("spirula", shutil.which("spirula") or "spirula")
    reserve = float(option("reserve_gib", "10"))
    if not math.isfinite(reserve) or reserve < 0:
        raise ValueError("reserve_gib must be finite and nonnegative")
    return root, str(exe), str(option("device")), reserve


def environment(root):
    cache = root / "caches"
    return dict(os.environ, APPDATA=str(root/"appdata/Roaming"), LOCALAPPDATA=str(root/"appdata/Local"),
                XDG_CACHE_HOME=str(cache), XDG_CONFIG_HOME=str(root/"appdata/config"),
                XDG_DATA_HOME=str(root/"appdata/data"), XDG_STATE_HOME=str(root/"appdata/state"),
                TEMP=str(cache/"tmp"), TMP=str(cache/"tmp"), TMPDIR=str(cache/"tmp"),
                PIP_CACHE_DIR=str(cache/"pip"), SS_LANG="en", PYTHONDONTWRITEBYTECODE="1",
                OMP_NUM_THREADS=os.environ.get("OMP_NUM_THREADS", "6"))


def layout(root):
    for sub in ("projects","caches/tmp","appdata/Roaming","appdata/Local","appdata/config","appdata/data","appdata/state"):
        (root/sub).mkdir(exist_ok=True,parents=True)


def venv_python(root):
    return root / "runtime/venv" / ("Scripts/python.exe" if os.name=="nt" else "bin/python")


def renderer(root):
    return root / "runtime/bin" / ("render.exe" if os.name=="nt" else "render")
