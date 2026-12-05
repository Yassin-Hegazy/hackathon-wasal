"""Colab VM: Proposed Civil Concept edits with Qwen-Image-Edit-2509 (Apache-2.0), 4-bit NF4 so it fits an L4.

usage: python qwen_edit.py /content/concepts            # reads prompts.json + src/*.jpg, writes <id>_after_raw.png
       python qwen_edit.py /content/concepts --only A --seeds 7,11
Several seeds per concept: <id>_s<seed>.png; the first seed is also copied to <id>_after_raw.png.

NF4 on every transformer layer gave pure noise (2026-12-05 run). The input/output projections, the timestep embedding
and the first block's modulation stay in bf16 (as in the diffusers Qwen-Image quantization examples); --skip-all-mod
also keeps every block's img_mod/txt_mod in bf16 (about +13 GB, needs the L4 to itself).
"""
import argparse, json, os, shutil, time
import torch
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("dir")
ap.add_argument("--only", default="")
ap.add_argument("--seeds", default="7,11")
ap.add_argument("--steps", type=int, default=40)
ap.add_argument("--cfg", type=float, default=4.0)
ap.add_argument("--model", default="Qwen/Qwen-Image-Edit-2509")
ap.add_argument("--skip-all-mod", action="store_true")
ap.add_argument("--tag", default="", help="suffix for output files (tests); tests never overwrite <id>_after_raw.png")
a = ap.parse_args()

import diffusers
from diffusers import BitsAndBytesConfig as DBnb
from transformers import BitsAndBytesConfig as TBnb, Qwen2_5_VLForConditionalGeneration
from diffusers import QwenImageTransformer2DModel
try:
    from diffusers import QwenImageEditPlusPipeline as Pipe
except ImportError:
    from diffusers import QwenImageEditPipeline as Pipe
print("diffusers", diffusers.__version__, Pipe.__name__, flush=True)
t0 = time.time()
q = dict(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16)
skip = ["img_in", "txt_in", "norm_out", "proj_out", "time_text_embed", "transformer_blocks.0.img_mod",
        "transformer_blocks.0.txt_mod"] + (["img_mod", "txt_mod"] if a.skip_all_mod else [])
tr = QwenImageTransformer2DModel.from_pretrained(a.model, subfolder="transformer",
                                                 quantization_config=DBnb(**q, llm_int8_skip_modules=skip),
                                                 torch_dtype=torch.bfloat16)
te = Qwen2_5_VLForConditionalGeneration.from_pretrained(a.model, subfolder="text_encoder",
                                                        quantization_config=TBnb(**q), torch_dtype=torch.bfloat16)
pipe = Pipe.from_pretrained(a.model, transformer=tr, text_encoder=te, torch_dtype=torch.bfloat16)
pipe.enable_model_cpu_offload()
print(f"loaded in {time.time() - t0:.0f} s", flush=True)

P = json.load(open(os.path.join(a.dir, "prompts.json")))
run = {}
for cid, c in P.items():
    if a.only and cid not in a.only.split(","):
        continue
    img = Image.open(os.path.join(a.dir, "src", c["src"])).convert("RGB")
    seeds = [int(s) for s in a.seeds.split(",")]
    for k, seed in enumerate(seeds):
        t1 = time.time()
        out = pipe(image=[img] if Pipe.__name__.endswith("PlusPipeline") else img, prompt=c["prompt"],
                   negative_prompt="blurry, distorted, text, watermark, cartoon, painting", true_cfg_scale=a.cfg,
                   num_inference_steps=a.steps, generator=torch.manual_seed(seed)).images[0]
        p = os.path.join(a.dir, f"{cid}_s{seed}{a.tag}.png")
        out.save(p)
        if k == 0 and not a.tag:
            shutil.copy(p, os.path.join(a.dir, f"{cid}_after_raw.png"))
        print(cid, seed, out.size, f"{time.time() - t1:.0f} s", flush=True)
    run[cid] = dict(model=a.model, seeds=seeds, steps=a.steps, true_cfg=a.cfg,
                    quant="nf4 4-bit transformer + text encoder", bf16_modules=skip)
json.dump(run, open(os.path.join(a.dir, f"run{a.tag}.json"), "w"), indent=1)
print("QWEN EDIT DONE", flush=True)
