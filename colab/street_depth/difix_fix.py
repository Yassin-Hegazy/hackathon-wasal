"""Run inside /content/difix_venv: clean splat renders with Difix (nvidia/difix_ref, single-step diffusion).

usage: difix_venv/bin/python difix_fix.py IN_DIR REF_DIR OUT_DIR
IN_DIR/*.png are renders; REF_DIR/<same name> is the nearest real frame (reference). Outputs keep the input size.
Runs in bfloat16 when its output on the first image matches float32 (mean abs diff < 0.02), else float32.
"""
import glob, os, sys, time
import numpy as np
import torch
from PIL import Image

sys.path[:0] = ["/content/Difix3D/src", "/content/Difix3D"]
from pipeline_difix import DifixPipeline

inp, ref, out = sys.argv[1:4]
os.makedirs(out, exist_ok=True)
files = sorted(glob.glob(os.path.join(inp, "*.png")))
t_load = time.time()
pipe32 = DifixPipeline.from_pretrained("nvidia/difix_ref", trust_remote_code=True).to("cuda")
pipe32.set_progress_bar_config(disable=True)


def run(pipe, f, dtype):
    name = os.path.basename(f)
    im = Image.open(f).convert("RGB")
    W, H = im.size
    w8, h8 = W // 8 * 8, H // 8 * 8
    r = Image.open(os.path.join(ref, name)).convert("RGB").resize((w8, h8), Image.BICUBIC)
    with torch.no_grad(), torch.autocast("cuda", dtype=dtype, enabled=dtype != torch.float32):
        o = pipe("remove degradation", image=im.resize((w8, h8), Image.BICUBIC), ref_image=r,
                 num_inference_steps=1, timesteps=[199], guidance_scale=0.0).images[0]
    return o.resize((W, H), Image.BICUBIC)


dtype = torch.float32
if files:
    a32 = np.asarray(run(pipe32, files[0], torch.float32), np.float32) / 255
    try:
        t = time.time()
        a16 = np.asarray(run(pipe32, files[0], torch.bfloat16), np.float32) / 255
        t16 = time.time() - t
        t = time.time()
        run(pipe32, files[0], torch.float32)
        t32 = time.time() - t
        diff = float(np.abs(a16 - a32).mean())
        if np.isfinite(a16).all() and diff < 0.02 and t16 < t32:
            dtype = torch.bfloat16
        print(f"difix dtype check: bf16 diff {diff:.4f}, {t16:.2f}s vs fp32 {t32:.2f}s -> {dtype}", flush=True)
    except Exception as e:  # noqa: BLE001
        print("bf16 check failed, fp32:", repr(e)[:200], flush=True)
print(f"load+check {time.time() - t_load:.0f}s", flush=True)
t = time.time()
for f in files:
    run(pipe32, f, dtype).save(os.path.join(out, os.path.basename(f)))
print(f"DIFIX fixed {len(files)} images in {time.time() - t:.1f}s ({dtype})", flush=True)
