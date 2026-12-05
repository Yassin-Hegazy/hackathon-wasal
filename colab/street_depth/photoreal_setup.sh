#!/bin/bash
# Fresh VM for the photoreal pass: gsplat (uploaded wheel, else built) + Difix venv. Log: /content/pr_setup.log
cd /content
(
  pip install -q uv
  uv venv -q /content/difix_venv --python 3.11
  [ -d Difix3D ] || git clone -q --depth 1 https://github.com/nv-tlabs/Difix3D.git
  VP=/content/difix_venv/bin/python
  uv pip install -q --python $VP torch==2.4.1 torchvision==0.19.1 --index-url https://download.pytorch.org/whl/cu121
  grep -v -E "^(torch|torchvision|wandb)" Difix3D/requirements.txt > /content/difix_req.txt
  uv pip install -q --python $VP -r /content/difix_req.txt "numpy<2" pillow
  $VP -c "import torch, diffusers; print('difix venv torch', torch.__version__, torch.cuda.is_available(), 'diffusers', diffusers.__version__)"
  $VP -c "from huggingface_hub import snapshot_download as s; print(s('nvidia/difix_ref'))" | tail -1
  echo DIFIX VENV DONE
) > /content/setup_difix.log 2>&1 &
pip install -q plyfile imageio imageio-ffmpeg jaxtyping rich ninja
cat > /content/rt.py <<'PY'
import torch
from gsplat import rasterization
m=torch.randn(100,3,device="cuda")*0.5; m[:,2]+=4
q=torch.zeros(100,4,device="cuda"); q[:,0]=1
s=torch.full((100,3),0.05,device="cuda"); o=torch.full((100,),0.9,device="cuda"); c=torch.rand(100,3,device="cuda")
K=torch.tensor([[[300.,0,160],[0,300,120],[0,0,1]]],device="cuda"); V=torch.eye(4,device="cuda")[None]
out,a,_=rasterization(m,q,s,o,c,V,K,320,240); print("RASTER OK", out.shape, float(out.mean()))
PY
pip install -q --no-deps /content/c3d/gsplat-*.whl
if ! python /content/rt.py 2>&1 | tail -2 | grep -q "RASTER OK"; then
  echo "wheel failed: building gsplat"
  pip uninstall -q -y gsplat
  rm -rf gsplat-src; mkdir -p /content/wheels
  git clone -q --recursive https://github.com/nerfstudio-project/gsplat.git gsplat-src
  cd gsplat-src && git checkout -q 0b4dddf04cb687367602c01196913cde6a743d70 && git submodule update -q --init --recursive
  sed -i 's/-std=c++17/-std=c++20/g' setup.py
  export TORCH_CUDA_ARCH_LIST="$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader | head -1)" MAX_JOBS=8
  time pip wheel --no-build-isolation --no-deps . -w /content/wheels > /content/pip_gsplat.log 2>&1; echo "build rc $?"
  pip install -q --no-deps /content/wheels/gsplat-*.whl; cd /content
fi
python /content/rt.py 2>&1 | tail -1
wait
tail -2 /content/setup_difix.log
echo PR SETUP DONE
