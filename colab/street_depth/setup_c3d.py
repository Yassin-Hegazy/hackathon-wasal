import subprocess, sys, glob
def sh(c):
    r = subprocess.run(c, shell=True, capture_output=True, text=True); print(c[:80], "->", r.returncode, (r.stdout + r.stderr)[-600:]); return r.returncode
print(sys.version)
sh("nvidia-smi --query-gpu=name,memory.total --format=csv")
sh("pip install -q plyfile imageio imageio-ffmpeg")
whl = glob.glob("/content/c3d/gsplat-*.whl")
if whl: sh(f"pip install -q --no-deps {whl[0]}")
sh("pip install -q jaxtyping rich ninja")
test = '''
import torch
from gsplat import rasterization
m=torch.randn(100,3,device="cuda")*0.5; m[:,2]+=4
q=torch.zeros(100,4,device="cuda"); q[:,0]=1
s=torch.full((100,3),0.05,device="cuda"); o=torch.full((100,),0.9,device="cuda"); c=torch.rand(100,3,device="cuda")
K=torch.tensor([[[300.,0,160],[0,300,120],[0,0,1]]],device="cuda"); V=torch.eye(4,device="cuda")[None]
out,a,_=rasterization(m,q,s,o,c,V,K,320,240); print("RASTER OK", out.shape, float(out.mean()))
'''
open("/content/c3d/t.py", "w").write(test)
if sh("cd /content/c3d && python t.py") != 0:
    print("wheel failed on this GPU: installing gsplat from PyPI (JIT build)")
    sh("pip uninstall -y gsplat; pip install -q gsplat==1.5.2")
    sh("cd /content/c3d && timeout 1500 python t.py")
