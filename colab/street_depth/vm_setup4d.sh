#!/bin/bash
# Colab VM (Py 3.13, torch 2.14.1+cu130): Depth Anything 3 + gsplat (main env) and Difix3D+ (own Py 3.11 venv).
#  - DA3 pins python<=3.13 and numpy<2: install --no-deps + its other deps (+ addict, which it imports but does not declare).
#  - gsplat @ DA3's pinned commit compiles .cu with -std=c++17; torch 2.14 headers need c++20: patch setup.py.
#  - Difix pins diffusers 0.25.1 / transformers 4.38 / hub 0.25.1: separate venv with torch 2.4.1+cu121.
cd /content
date -u
mkdir -p /content/clips /content/masks/F /content/masks/B /content/out4d
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
# ---- DA3
[ -d Depth-Anything-3 ] || git clone -q --depth 1 https://github.com/ByteDance-Seed/Depth-Anything-3.git
cd Depth-Anything-3
python - <<'EOF'
import tomllib
deps = tomllib.load(open("pyproject.toml", "rb"))["project"]["dependencies"]
skip = ("torch", "torchvision", "numpy", "xformers")
open("/content/da3_deps.txt", "w").write("\n".join([d for d in deps if not d.replace(" ", "").lower().startswith(skip)] + ["addict"]) + "\n")
EOF
pip install -q -r /content/da3_deps.txt > /content/pip_da3.log 2>&1; echo "DA3 deps rc $?"
pip install -q --no-deps --ignore-requires-python -e . >> /content/pip_da3.log 2>&1; echo "DA3 pkg rc $?"
python -c "from depth_anything_3.api import DepthAnything3; print('DA3 import OK')" 2>&1 | tail -1
cd /content
# ---- Difix venv (in the background while gsplat compiles)
(
  pip install -q uv
  uv venv -q /content/difix_venv --python 3.11
  [ -d Difix3D ] || git clone -q --depth 1 https://github.com/nv-tlabs/Difix3D.git
  VP=/content/difix_venv/bin/python
  uv pip install -q --python $VP torch==2.4.1 torchvision==0.19.1 --index-url https://download.pytorch.org/whl/cu121
  grep -v -E "^(torch|torchvision|wandb)" Difix3D/requirements.txt > /content/difix_req.txt
  uv pip install -q --python $VP -r /content/difix_req.txt "numpy<2" pillow
  # ProPainter (video inpainting, removes cars using the other frames) in the same py3.11 / torch 2.4 venv
  [ -d ProPainter ] || git clone -q --depth 1 https://github.com/sczhou/ProPainter.git
  uv pip install -q --python $VP av addict einops future scipy opencv-python-headless matplotlib scikit-image imageio-ffmpeg pyyaml requests timm yapf
  $VP -c "import torch, diffusers; print('difix venv torch', torch.__version__, torch.cuda.is_available(), 'diffusers', diffusers.__version__)"
  echo DIFIX VENV DONE
) > /content/setup_difix.log 2>&1 &
# ---- gsplat (cached wheel if uploaded to /content/wheels, else build one and keep it for download)
mkdir -p /content/wheels
if ls /content/wheels/gsplat-*.whl >/dev/null 2>&1; then
  pip install -q --no-deps /content/wheels/gsplat-*.whl > /content/pip_gsplat.log 2>&1; echo "gsplat wheel rc $?"
  pip install -q jaxtyping rich >> /content/pip_gsplat.log 2>&1
else
  rm -rf gsplat-src
  git clone -q --recursive https://github.com/nerfstudio-project/gsplat.git gsplat-src
  cd gsplat-src && git checkout -q 0b4dddf04cb687367602c01196913cde6a743d70 && git submodule update -q --init --recursive
  sed -i 's/-std=c++17/-std=c++20/g' setup.py
  GPU=$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader | head -1)
  export TORCH_CUDA_ARCH_LIST="$GPU" MAX_JOBS=8
  time pip wheel --no-build-isolation --no-deps . -w /content/wheels > /content/pip_gsplat.log 2>&1; echo "gsplat wheel build rc $?"
  pip install -q /content/wheels/gsplat-*.whl >> /content/pip_gsplat.log 2>&1; echo "gsplat install rc $?"
  cd /content
fi
python -c "import gsplat; from gsplat import rasterization; print('gsplat', gsplat.__version__, 'OK')" 2>&1 | tail -1
wait
tail -3 /content/setup_difix.log
date -u
echo SETUP4D DONE
