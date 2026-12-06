"""Sky masks for splat / Difix frames, with the white halos that splats leave around roof lines folded into the sky,
and an optional clean-sky composite.

    python skyfix.py --dirs out/difix/raised_before,out/difix/high_before --masks out/sky [--clean out/clean]

Sky = SegFormer-B5 (ADE20K, class 2 'sky'), probabilities averaged over +-2 frames (the camera moves a few pixels a
frame, so this only stops the mask flickering). Halo grow: pixels next to the sky that are near-white or near the
frame's own sky colour join it, up to HALO px from the model's mask. Masks are written as <masks>/<dir name>/<frame>.png.
--clean: sky pixels are replaced by a smooth sky fitted to the frame's own clear sky (per-channel quadratic in the
row, smoothed over time), feathered at the edge -> <clean>/<dir name>/<frame>.png.
"""
import argparse, glob, os, time

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image
from transformers import SegformerForSemanticSegmentation

ap = argparse.ArgumentParser()
ap.add_argument("--dirs", required=True)
ap.add_argument("--masks", required=True)
ap.add_argument("--clean", default="")
ap.add_argument("--halo", type=int, default=28)
ap.add_argument("--pmin", type=float, default=0.3, help="halo grow only into pixels the model gives at least this sky probability")
ap.add_argument("--model", default="nvidia/segformer-b5-finetuned-ade-640-640")
a = ap.parse_args()
dev = "cuda"
model = SegformerForSemanticSegmentation.from_pretrained(a.model).to(dev).half().eval()
MEAN = torch.tensor([0.485, 0.456, 0.406], device=dev)[:, None, None]
STD = torch.tensor([0.229, 0.224, 0.225], device=dev)[:, None, None]


def sky_prob_sq(x):
    """x: (B,3,s,s) -> (B,1,s,s) sky probability, the model run at 640 x 640."""
    s = x.shape[-1]
    x = F.interpolate(x, size=(640, 640), mode="bilinear", align_corners=False)
    x = ((x - MEAN) / STD).half()
    with torch.no_grad():
        lg = model(pixel_values=x).logits.float()
    p = lg.softmax(1)[:, 2:3]                       # sky only, then upsample (150 full-size maps would need GBs)
    return F.interpolate(p, size=(s, s), mode="bilinear", align_corners=False)


def sky_prob(imgs):
    """imgs: (B,3,H,W) float 0..1 on GPU, W > H -> (B,H,W) sky probability from two square tiles at about native
    resolution (left and right, blended across the overlap): sharper edges than one squashed 640 x 640 pass."""
    B, _, H, W = imgs.shape
    if W <= H:
        return sky_prob_sq(F.interpolate(imgs, size=(H, H)))[:, 0]
    pl = sky_prob_sq(imgs[..., :H]); pr = sky_prob_sq(imgs[..., W - H:])
    out = torch.zeros(B, 1, H, W, device=dev); wsum = torch.zeros(1, 1, 1, W, device=dev)
    ramp = torch.ones(H, device=dev); ov = 2 * H - W
    if ov > 0:
        ramp[H - ov:] = torch.linspace(1, 0, ov, device=dev)
    out[..., :H] += pl * ramp; wsum[..., :H] += ramp
    out[..., W - H:] += pr * ramp.flip(0); wsum[..., W - H:] += ramp.flip(0)
    return (out / wsum.clamp(min=1e-6))[:, 0]


def dil(m, r):
    return F.max_pool2d(m[None, None], 2 * r + 1, 1, r)[0, 0]


def fit_sky(img, core):
    """Per-channel quadratic in the row over clear-sky pixels -> coefficients (3,3) or None."""
    ys, xs = torch.nonzero(core, as_tuple=True)
    if len(ys) < 3000:
        return None
    sel = torch.randperm(len(ys), device=dev)[:20000]
    ys, xs = ys[sel], xs[sel]
    y = ys.float() / img.shape[1]
    A = torch.stack([torch.ones_like(y), y, y * y], 1)
    B = img[:, ys, xs].T
    return torch.linalg.lstsq(A, B).solution          # (3 coef, 3 ch)


for d in a.dirs.split(","):
    t0 = time.time()
    name = os.path.basename(d.rstrip("/"))
    files = sorted(glob.glob(f"{d}/*.png"))
    os.makedirs(f"{a.masks}/{name}", exist_ok=True)
    if a.clean:
        os.makedirs(f"{a.clean}/{name}", exist_ok=True)
    imgs, probs = [], []
    for i in range(0, len(files), 4):
        b = torch.stack([torch.tensor(np.asarray(Image.open(f).convert("RGB")), device=dev).permute(2, 0, 1).float() / 255
                         for f in files[i:i + 4]])
        probs.append(sky_prob(b).half().cpu())
        imgs += [x.half().cpu() for x in b]
    P = torch.cat(probs)
    w = torch.tensor([0.15, 0.2, 0.3, 0.2, 0.15])
    n = len(files)
    coefs = []
    masks = []
    for k in range(n):
        idx = [min(max(k + j, 0), n - 1) for j in range(-2, 3)]
        p = sum(w[j] * P[idx[j]].float() for j in range(5)).to(dev)
        img = imgs[k].to(dev).float()
        S0 = (p > 0.5).float()
        core = (1 - dil(1 - S0, 10)) > 0.5                   # clear sky, 10 px away from anything else
        c = fit_sky(img, core)
        skycol = img[:, core].mean(1) if core.any() else torch.tensor([0.62, 0.74, 0.88], device=dev)
        lum = img.mean(0); sat = img.max(0).values - img.min(0).values
        near_sky = (img - skycol[:, None, None]).abs().max(0).values < 0.07
        mu = F.avg_pool2d(lum[None, None], 5, 1, 2)[0, 0]
        smooth = (F.avg_pool2d((lum * lum)[None, None], 5, 1, 2)[0, 0] - mu * mu).clamp(min=0).sqrt() < 0.05
        haloish = (((lum > 0.80) & (sat < 0.16)) | near_sky) & smooth & (p > a.pmin)
        cap = dil(S0, a.halo) > 0.5
        S = S0.clone()
        for _ in range(a.halo // 2):
            S = torch.maximum(S, (dil(S, 2) > 0.5).float() * haloish.float() * cap.float())
        masks.append(S.bool().cpu())
        coefs.append(c)
        Image.fromarray((S.cpu().numpy() * 255).astype(np.uint8)).save(f"{a.masks}/{name}/{os.path.basename(files[k])}")
    if a.clean:
        # fill gaps, then smooth the sky colour over time (it should not flicker)
        good = [k for k in range(n) if coefs[k] is not None]
        if good:
            for k in range(n):
                if coefs[k] is None:
                    coefs[k] = coefs[min(good, key=lambda g: abs(g - k))]
            Cs = torch.stack(coefs)
            Cs = torch.stack([Cs[max(0, k - 6):k + 7].mean(0) for k in range(n)])
        H, W = imgs[0].shape[1:]
        yy = (torch.arange(H, device=dev).float() + 0.5) / H
        A = torch.stack([torch.ones_like(yy), yy, yy * yy], 1)
        gen = torch.Generator(device=dev).manual_seed(0)
        for k in range(n):
            img = imgs[k].to(dev).float()
            if good:
                col = (A @ Cs[k].to(dev)).T[:, :, None].expand(3, H, W)        # (3,H,W)
            else:
                col = torch.tensor([0.62, 0.74, 0.88], device=dev)[:, None, None].expand(3, H, W)
            col = col + 0.004 * torch.randn(1, H, W, device=dev, generator=gen)
            m = masks[k].to(dev).float()[None, None]
            g = torch.tensor([np.exp(-(i - 3) ** 2 / (2 * 1.3 ** 2)) for i in range(7)], device=dev).float()
            g = g / g.sum()
            m = F.conv2d(F.pad(m, (3, 3, 0, 0), mode="replicate"), g.view(1, 1, 1, 7))
            m = F.conv2d(F.pad(m, (0, 0, 3, 3), mode="replicate"), g.view(1, 1, 7, 1))[0, 0]
            out = img * (1 - m) + col.clamp(0, 1) * m
            Image.fromarray((out.permute(1, 2, 0).clamp(0, 1).cpu().numpy() * 255 + 0.5).astype(np.uint8)).save(
                f"{a.clean}/{name}/{os.path.basename(files[k])}")
    frac = float(torch.stack([m.float().mean() for m in masks]).mean())
    print(f"sky {name}: {n} frames, mean sky share {frac:.3f}, {time.time() - t0:.0f}s", flush=True)
print("DONE skyfix", flush=True)
