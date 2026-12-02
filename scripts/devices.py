import re
import subprocess


def available_gpus(executable, env, cwd):
    output=subprocess.check_output([executable,"sam","devices"],env=env,cwd=cwd,timeout=60).decode("utf-8","replace")
    devices=[]
    for line in output.splitlines():
        match=re.match(r"^\s*\d+\s+(.+?)\s+(discrete|integrated)\s+.*\s+ok\s*$",line,re.I)
        if match:
            devices.append(match[1].strip())
    return devices,output


def choose_gpu(devices, requested):
    if requested and devices.count(requested)==1:
        return requested
    if not requested and len(devices)==1:
        return devices[0]
    raise ValueError(f"Select an available hardware GPU using setup_studio.py --device NAME. Devices: {devices}")
