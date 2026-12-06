"""Clean a street splat off the drive line with Difix-fixed views (the Difix3D+ idea: distil the 2D fixes back into 3D).

    python gs_refine.py --ply splat.ply --cams cams.npz --difix out/difix --views raised,high,crane --mode before \
        --out splat_refined.ply [--iters 4000]

Targets:
  * anchors   the splat's own renders from the dashcam poses (path 'drive'), made once before training, so the view
              the splat was trained on stays as it was
  * pseudo    Difix outputs of the same splat from raised / high / crane poses (concept3d.py --frames + difix_fix.py),
              weighted lower, because Difix invents detail that differs a little from view to view
No densification: only the existing Gaussians move and recolour; near-transparent ones are dropped at the end.
Output: the refined PLY plus refine.json (losses, PSNR on held-out pseudo views before / after).
"""
import argparse, glob, json, math, os, sys, time

import numpy as np
import torch
import torch.nn.functional as Fnn
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splat_geo import load_ply, save_ply  # noqa: E402
from gsplat import rasterization  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--ply", required=True)
ap.add_argument("--cams", required=True)
ap.add_argument("--difix", required=True)
ap.add_argument("--views", default="raised,high,crane")
ap.add_argument("--mode", default="before")
ap.add_argument("--out", required=True)
ap.add_argument("--iters", type=int, default=4000)
ap.add_argument("--scale", type=float, default=0.5, help="training resolution as a share of the frames'")
ap.add_argument("--w-pseudo", type=float, default=0.6)
ap.add_argument("--anchor-every", type=int, default=2)
ap.add_argument("--min-opacity", type=float, default=0.01)
ap.add_argument("--sky", default="", help="skyfix.py masks dir: in pseudo views, sky pixels get the background sky as "
                "target and an alpha penalty (pushes the white roof-line halos out of the splat)")
ap.add_argument("--w-sky", type=float, default=0.5)
a = ap.parse_args()
while os.environ.get("SKY_WAIT", "/content/sky_ok") and not os.path.exists(os.environ.get("SKY_WAIT", "/content/sky_ok")):
    time.sleep(10)          # wait until the sky masks are final (skyfix.py rerun), see photoreal_v3.sh
dev = "cuda"
torch.manual_seed(0)
C = np.load(a.cams)
W0, H0 = int(C["W"]), int(C["H"])
W, H = int(W0 * a.scale) // 2 * 2, int(H0 * a.scale) // 2 * 2
sx, sy = W / W0, H / H0
up = C["up"].astype(np.float64)

G = load_ply(a.ply)
t = lambda x: torch.tensor(np.ascontiguousarray(x), dtype=torch.float32, device=dev)
P = {"means": t(G["means"]), "sh0": t(G["sh0"][:, None, :]), "shN": t(G["shN"]), "opacity": t(G["opacity"]),
     "scales": t(G["scales"]), "quats": t(G["quats"])}
for v in P.values():
    v.requires_grad_(True)
extent = float(np.percentile(np.linalg.norm(G["means"] - G["means"].mean(0), axis=1), 90))
lrs = dict(means=1.6e-5 * extent, sh0=2.5e-3, shN=2.5e-3 / 20, opacity=2.5e-2, scales=2.5e-3, quats=1e-3)
opt = torch.optim.Adam([{"params": [P[k]], "lr": lrs[k]} for k in P], eps=1e-15)
print(f"{len(G['means'])} Gaussians, extent {extent:.1f} m, train {W}x{H}", flush=True)


def Ks(K):
    K = K.copy(); K[0] *= sx; K[1] *= sy
    return K


ys_, xs_ = np.mgrid[0:H, 0:W] + 0.5


def sky(vm, K):
    d = np.stack([(xs_ - K[0, 2]) / K[0, 0], (ys_ - K[1, 2]) / K[1, 1], np.ones_like(xs_)], -1)
    dw = d @ np.linalg.inv(vm)[:3, :3].T
    e = np.clip((dw @ up) / np.linalg.norm(dw, axis=-1), 0, 0.6)[..., None]
    return (np.array([0.80, 0.85, 0.90]) * (1 - e / 0.6) + np.array([0.52, 0.68, 0.88]) * (e / 0.6)).astype(np.float32)


def render(vm, K, params=P):
    out, alpha, _ = rasterization(params["means"], Fnn.normalize(params["quats"], dim=-1), torch.exp(params["scales"]),
                                  torch.sigmoid(params["opacity"]), torch.cat([params["sh0"], params["shN"]], 1),
                                  torch.tensor(vm, device=dev)[None], torch.tensor(K, device=dev)[None], W, H,
                                  sh_degree=3, packed=False)
    return out[0], alpha[0]


def ssim(x, y):
    x = x.permute(2, 0, 1)[None]; y = y.permute(2, 0, 1)[None]
    k = torch.tensor([math.exp(-(i - 5) ** 2 / 4.5) for i in range(11)], device=dev); k = (k / k.sum())
    w = (k[:, None] * k[None, :])[None, None].repeat(3, 1, 1, 1)
    f = lambda z: Fnn.conv2d(z, w, padding=5, groups=3)
    mx, my = f(x), f(y)
    vx, vy, cxy = f(x * x) - mx ** 2, f(y * y) - my ** 2, f(x * y) - mx * my
    c1, c2 = 0.01 ** 2, 0.03 ** 2
    return (((2 * mx * my + c1) * (2 * cxy + c2)) / ((mx ** 2 + my ** 2 + c1) * (vx + vy + c2))).mean()


views = []   # (viewmat, K, sky, target (H,W,3) float16 on GPU, weight, kind, sky mask (H,W) or None)
with torch.no_grad():
    vd, Kd = C["drive_view"], C["drive_K"]
    for k in range(0, len(vd), a.anchor_every):
        K = Ks(Kd[k]); s = sky(vd[k], K)
        rgb, al = render(vd[k], K)
        tgt = (rgb + (1 - al) * torch.tensor(s, device=dev)).clamp(0, 1)
        views.append((vd[k], K, s, tgt.half(), 1.0, "anchor", None))
    for name in a.views.split(","):
        files = sorted(glob.glob(f"{a.difix}/{name}_{a.mode}/*.png"))
        for f in files:
            k = int(os.path.basename(f)[:-4])
            K = Ks(C[f"{name}_K"][k]); vm = C[f"{name}_view"][k]
            im = np.asarray(Image.open(f).convert("RGB").resize((W, H), Image.BICUBIC), np.float32) / 255
            s = sky(vm, K); m = None
            mf = f"{a.sky}/{name}_{a.mode}/{os.path.basename(f)}"
            if a.sky and os.path.exists(mf):
                m = np.asarray(Image.open(mf).resize((W, H), Image.NEAREST), np.float32)[..., None] / 255
                im = im * (1 - m) + s * m
                m = t(m[..., 0]).half()
            views.append((vm, K, s, t(im).half(), a.w_pseudo, name, m))
kinds = [v[5] for v in views]
held = [i for i, v in enumerate(views) if v[5] != "anchor"][7::23]     # held-out pseudo views for PSNR
train = [i for i in range(len(views)) if i not in set(held)]
print("views:", {k: kinds.count(k) for k in set(kinds)}, "held out", len(held), flush=True)


def psnr(ids):
    with torch.no_grad():
        e = []
        for i in ids:
            vm, K, s, tgt, _, _, _ = views[i]
            rgb, al = render(vm, K)
            img = (rgb + (1 - al) * torch.tensor(s, device=dev)).clamp(0, 1)
            e.append(float(10 * torch.log10(1 / Fnn.mse_loss(img, tgt.float()))))
        return float(np.mean(e)) if e else None


info = dict(n_gauss_in=len(G["means"]), views={k: kinds.count(k) for k in set(kinds)}, psnr_held_before=psnr(held),
            psnr_anchor_before=psnr([i for i in train if kinds[i] == "anchor"][::5]))
print("before:", info["psnr_held_before"], info["psnr_anchor_before"], flush=True)
t0 = time.time()
for it in range(a.iters):
    i = train[np.random.randint(len(train))]
    vm, K, s, tgt, w, _, m = views[i]
    rgb, al = render(vm, K)
    img = rgb + (1 - al) * torch.tensor(s, device=dev)
    tg = tgt.float()
    loss = w * (0.8 * (img - tg).abs().mean() + 0.2 * (1 - ssim(img, tg)))
    if m is not None:
        loss = loss + a.w_sky * (al[..., 0] * m.float()).sum() / (m.float().sum() + 1.0)
    loss = loss + 1e-3 * torch.sigmoid(P["opacity"]).mean()          # mild push to drop floaters
    opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
    if it % 500 == 0:
        print(f"it {it} loss {float(loss):.4f} {time.time() - t0:.0f}s", flush=True)
info.update(psnr_held_after=psnr(held), psnr_anchor_after=psnr([i for i in train if kinds[i] == "anchor"][::5]),
            seconds=round(time.time() - t0))
op = torch.sigmoid(P["opacity"]).detach().cpu().numpy()
keep = op > a.min_opacity
out = {"means": P["means"], "sh0": P["sh0"][:, 0], "shN": P["shN"], "opacity": P["opacity"], "scales": P["scales"],
       "quats": Fnn.normalize(P["quats"], dim=-1)}
save_ply(a.out, {k: v.detach().cpu().numpy()[keep].astype(np.float32) for k, v in out.items()})
info["n_gauss_out"] = int(keep.sum())
json.dump(info, open(os.path.splitext(a.out)[0] + "_refine.json", "w"), indent=1)
print("after:", info, flush=True)
print("DONE gs_refine", flush=True)
