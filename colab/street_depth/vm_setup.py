# Colab cell: environment probe + installs for vm_run.py
import subprocess, sys, time, os
print("python", sys.version)
print(subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv"], capture_output=True, text=True).stdout)
t = time.time()
pkgs = [
    "git+https://github.com/apple-aiml-research/ml-depth-pro-2",
    "git+https://github.com/microsoft/MoGe.git",
    "rfdetr",
    "supervision",
    "av",
]
r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", *pkgs], capture_output=True, text=True)
print("pip rc", r.returncode, round(time.time() - t), "s")
print(r.stdout[-1500:], r.stderr[-3000:])
import importlib
for m in ["torch", "transformers", "depth_pro_2", "moge", "rfdetr", "supervision", "av", "timm"]:
    try:
        mod = importlib.import_module(m)
        print(m, getattr(mod, "__version__", "ok"))
    except Exception as e:
        print(m, "IMPORT FAIL", repr(e))
import torch
print("cuda", torch.cuda.is_available(), torch.version.cuda)
os.makedirs("/content/clips", exist_ok=True)
os.makedirs("/content/out", exist_ok=True)
