"""Use the configured environment for every skill script, including in a fresh Codex session."""
import subprocess
import sys
import os
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent/"scripts"))
from settings import SKILL, environment, settings, venv_python

TOOLS = ("studio", "preview", "masks", "surface")
if __name__=="__main__":
    if len(sys.argv)<2 or sys.argv[1] not in TOOLS:
        sys.exit("Usage: python run.py {studio|preview|masks|surface} ...")
    root = settings()[0]
    python = venv_python(root)
    interpreter = str(python) if python.is_file() else sys.executable
    worker_env = environment(root)
    # Python on Windows locates user-installed packages via APPDATA. Redirect it for
    # native engine processes in common.py, after the worker has loaded Python modules.
    if os.name=="nt":
        for key in ("APPDATA","LOCALAPPDATA"):
            if key in os.environ:
                worker_env[key] = os.environ[key]
            else:
                worker_env.pop(key,None)
    probe = subprocess.run([interpreter,"-B","-c","import numpy, PIL"],env=worker_env,capture_output=True)
    if probe.returncode:
        sys.exit("Missing Python dependencies. Run python setup_studio.py --install-python in this checkout.")
    cmd = [interpreter, "-B", str(SKILL/"scripts"/(sys.argv[1]+".py")), *sys.argv[2:]]
    sys.exit(subprocess.call(cmd,env=worker_env))
