#!/bin/bash
# concept edits: install + fetch weights now (network only), run once the GPU is free (after POST4 EXIT)
cd /content
date -u
pip install -q -U "diffusers>=0.36" bitsandbytes accelerate > /content/qwen_pip.log 2>&1; echo pip rc $?
python -c "import diffusers, bitsandbytes; print('diffusers', diffusers.__version__, 'bnb', bitsandbytes.__version__)"
python -c "
from huggingface_hub import snapshot_download
p = snapshot_download('Qwen/Qwen-Image-Edit-2509', allow_patterns=['*.json', '*.safetensors', '*.txt', 'tokenizer/*', 'processor/*'])
print('weights at', p)"
date -u
until grep -q 'POST4 EXIT' /content/post4_chain.log 2>/dev/null; do sleep 20; done
python /content/qwen_edit.py /content/concepts --seeds 7,11 > /content/qwen_edit.log 2>&1
tail -8 /content/qwen_edit.log
cd /content/concepts && zip -q /content/concepts.zip *.png run.json
echo QWEN EXIT
