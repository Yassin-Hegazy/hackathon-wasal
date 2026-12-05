"""Colab VM, v4 street splat (car-free): trained on ProPainter-inpainted frames (every vehicle and person removed),
so the street is empty. v2 notes below still apply.

v2 street splat: 3D Gaussians + DA3 metric depth supervision + Difix (diffusion) novel-view repair.

What v1 lacked, and v2 adds:
  depth     rendered expected depth pulled to DA3 metric depth on static pixels -> geometry, fewer floaters off-path
  sky       alpha penalty on sky pixels + a view-dependent sky gradient behind the splat (no grey haze blobs)
  regs      opacity + anisotropy (needle) penalties; final prune of near-camera / transparent Gaussians
  exposure  per-image colour affine during training only (dashcam auto-exposure would otherwise bake into SH)
  Difix     at two points in training, render shifted / raised views, clean them with nvidia/difix_ref (one-step
            diffusion, reference = nearest real frame), add them as pseudo ground truth (Difix3D+ progressive update),
            and run Difix once more on the final videos (Difix3D+ real-time post-pass)
  test      every 8th view held out of training; masked PSNR before and after the Difix rounds

usage: python gs_train_v2.py --tag F_v2 [--iters 15000] [--width 960]
inputs : /content/out4d/<tag>/da3_pred.npz, run.json, frames/*.jpg ; /content/masks/<clip>/seg.npz
outputs: /content/out4d/<tag>/gs4/ splat.ply, train.json, renders/*.mp4 (+ *_difix.mp4), stills/*.png
"""
import argparse, glob, json, math, os, shutil, subprocess, time
import numpy as np
import torch
import torch.nn.functional as Fnn
from PIL import Image
from gsplat import rasterization
from gsplat.strategy import DefaultStrategy
from scipy.spatial.transform import Rotation as Rot, Slerp
import imageio.v2 as iio

ap = argparse.ArgumentParser()
ap.add_argument("--tag", default="F_v2")
ap.add_argument("--iters", type=int, default=15000)
ap.add_argument("--width", type=int, default=960)
ap.add_argument("--init-stride", type=int, default=3)
ap.add_argument("--max-seed", type=int, default=1_500_000)
ap.add_argument("--max-depth", type=float, default=80.0)
ap.add_argument("--difix-at", default="6000,9500", help="iterations of the Difix pseudo-view rounds ('' = off)")
ap.add_argument("--difix-every", type=int, default=3, help="every k-th train view gets pseudo views")
ap.add_argument("--inp-weight", type=float, default=0.35, help="loss weight on inpainted (car/person) pixels")
ap.add_argument("--inp-masks", default="", help="inpaint_prep dir (meta.json + masks/): weight only what ProPainter filled")
ap.add_argument("--post", action="store_true", help="also run the (slow, ~2 s/frame on L4) Difix post-pass on whole videos")
ap.add_argument("--render-only", action="store_true")
ap.add_argument("--paths", default="drive,raised,sweep,high", help="which videos to render")
a = ap.parse_args()
dev = "cuda"
root = f"/content/out4d/{a.tag}"
gdir = f"{root}/gs4"
for d in ("renders", "stills"):
    os.makedirs(f"{gdir}/{d}", exist_ok=True)
DIFIX_PY, DIFIX_SCRIPT = "/content/difix_venv/bin/python", "/content/difix_fix.py"
run = json.load(open(f"{root}/run.json"))
P = np.load(f"{root}/da3_pred.npz")
D = P["depth"].astype(np.float32)
conf = P["conf"].astype(np.float32)
E = P["exts"].astype(np.float32)
K0 = P["ixts"].astype(np.float32)
src = P["src_idx"]
N, h, w = D.shape
clip = "F" if run["clip"].startswith("F_") else "B"
fps_in = float(run["fps"])
test_ids = [i for i in range(N) if i % 8 == 4]
train_ids = [i for i in range(N) if i % 8 != 4]
print(f"N={N} train={len(train_ids)} test={len(test_ids)}", flush=True)

# ---------------- masks
sg = np.load(f"/content/masks/{clip}/seg.npz")
id2 = {int(k): v.lower() for k, v in json.loads(str(sg["id2label"])).items()}
DYN = {"car", "bus", "truck", "motorcycle", "bicycle", "person", "bicyclist", "motorcyclist", "other rider", "other vehicle",
       "trailer", "caravan", "on rails", "boat", "wheeled slow", "ego vehicle"}
dyn_ids = [k for k, v in id2.items() if v in DYN]
sky_ids = [k for k, v in id2.items() if v == "sky"]
road_ids = [k for k, v in id2.items() if v in {"road", "lane marking - general", "lane marking - crosswalk", "crosswalk - plain",
                                              "bike lane", "service lane", "parking", "manhole", "pothole"}]
seg_idx = sg["frame_idx"]


def labels_at(i, hw):
    k = int(np.argmin(np.abs(seg_idx - src[i])))
    return np.asarray(Image.fromarray(sg["labels"][k].astype(np.uint16)).resize((hw[1], hw[0]), Image.NEAREST))


def dilate(m, r):
    t = torch.from_numpy(m.astype(np.float32))[None, None]
    return (Fnn.max_pool2d(t, 2 * r + 1, 1, r)[0, 0] > 0).numpy()


frames = sorted(glob.glob(f"{root}/frames/*.jpg"))
assert len(frames) == N, (len(frames), N)
W = a.width
H = int(round(Image.open(frames[0]).height * W / Image.open(frames[0]).width / 2)) * 2
sx, sy = W / w, H / h
K = K0.copy()
K[:, 0, :] *= sx
K[:, 1, :] *= sy
Ks = torch.tensor(K, device=dev)
w2c = np.tile(np.eye(4, dtype=np.float32), (N, 1, 1))
w2c[:, :3, :4] = E
viewmats = torch.tensor(w2c, device=dev)
c2w = np.linalg.inv(w2c)
cam_c = c2w[:, :3, 3]

# ---- v3: parked vs moving vehicles. A vehicle pixel is static when its DA3 depth, re-projected into views i±2, i±4,
# lands on vehicle pixels at the same depth (20 %). Moving traffic (and every person) stays masked; parked cars are kept.
from scipy import ndimage
PERSON = {"person", "bicyclist", "motorcyclist", "other rider"}
veh_ids = [k for k, v in id2.items() if v in DYN and v not in PERSON and v != "ego vehicle"]
ppl_ids = [k for k, v in id2.items() if v in PERSON or v == "ego vehicle"]
Llo = [labels_at(i, (h, w)) for i in range(N)]
VEH = [np.isin(L, veh_ids) for L in Llo]


def moving_lo(i):
    V = VEH[i]
    mov = np.isin(Llo[i], ppl_ids)
    ys, xs = np.nonzero(V)
    if len(ys) == 0:
        return mov, 0, 0
    z = D[i][ys, xs]
    pc = np.stack([(xs - K0[i, 0, 2]) / K0[i, 0, 0] * z, (ys - K0[i, 1, 2]) / K0[i, 1, 1] * z, z, np.ones_like(z)], 1)
    pw = (c2w[i] @ pc.T).T
    cons = np.zeros(len(ys)); val = np.zeros(len(ys))
    for j in (i - 4, i - 2, i + 2, i + 4):
        if j < 0 or j >= N:
            continue
        q = (w2c[j] @ pw.T).T[:, :3]
        zj = q[:, 2]
        u = np.round(q[:, 0] / np.maximum(zj, 1e-3) * K0[j, 0, 0] + K0[j, 0, 2]).astype(int)
        v = np.round(q[:, 1] / np.maximum(zj, 1e-3) * K0[j, 1, 1] + K0[j, 1, 2]).astype(int)
        ok = (zj > 0.5) & (u >= 0) & (u < w) & (v >= 0) & (v < h)
        uu, vv = np.clip(u, 0, w - 1), np.clip(v, 0, h - 1)
        # DA3 per-frame depth jitters 5-12 % on parked cars; moving ones are off by 30-160 % -> 20 % tolerance
        same = ok & (np.abs(D[j][vv, uu] - zj) / np.maximum(zj, 1e-3) < 0.20) & VEH[j][vv, uu]
        cons += same; val += ok
    # per-pixel score, smoothed inside the vehicle mask (blobs merge parked rows with passing cars, so no blob vote)
    sc = np.zeros(V.shape, np.float32); wt = np.zeros(V.shape, np.float32)
    sc[ys, xs] = cons / np.maximum(val, 1); wt[ys, xs] = val > 0
    num, den = ndimage.uniform_filter(sc * wt, 7), ndimage.uniform_filter(wt, 7)
    st = V & (np.where(den > 0, num / np.maximum(den, 1e-6), 0) > 0.5)
    st = ndimage.binary_opening(st, iterations=1)
    lab, nl = ndimage.label(st)
    keep_ids = []
    for c in range(1, nl + 1):
        blob = lab == c
        if blob.sum() < 40:
            continue
        ring = ndimage.binary_dilation(blob, iterations=3) & ~blob
        if (ring & V & ~st).sum() > 0.6 * ring.sum():   # a 'static' patch inside a moving car (flat panel) -> moving
            continue
        keep_ids.append(c)
    st = np.isin(lab, keep_ids)
    mov |= V & ~st
    return mov, int(st.sum()), int(V.sum())


imgs, keep_m, wmap, sky_m, dyn_m_lo, sky_lo, road_lo = [], [], [], [], [], [], []
ALL_DYN = [k for k, v in id2.items() if v in DYN]
inp_frac = []
IMETA = json.load(open(f"{a.inp_masks}/meta.json")) if a.inp_masks else None
for i in range(N):
    imgs.append(np.asarray(Image.open(frames[i]).convert("RGB").resize((W, H), Image.BICUBIC), np.float32) / 255)
    L = labels_at(i, (H, W))
    if a.inp_masks:                                  # v5: only moving traffic was removed, parked cars are real pixels
        km = int(round((src[i] / 30.0 - IMETA["t0"]) * IMETA["fps"]))
        inp = np.asarray(Image.open(f"{a.inp_masks}/masks/{km:05d}.png").resize((W, H), Image.NEAREST)) > 127
    else:
        inp = dilate(np.isin(L, ALL_DYN), 6)         # pixels ProPainter filled in (cars, people): weaker evidence
    sky = np.isin(L, sky_ids)
    band = dilate(sky, 3) & dilate(~sky, 3)          # skyline seam: label edge is unreliable, train neither way
    keep = ~sky & ~band
    keep_m.append(keep)
    wmap.append(keep.astype(np.float32) * np.where(inp, a.inp_weight, 1.0).astype(np.float32))
    inp_frac.append(float(inp.mean()))
    sky_m.append(sky & ~band)
    dyn_m_lo.append(np.zeros((h, w), bool))
    sky_lo.append(np.isin(Llo[i], sky_ids))
    road_lo.append(np.isin(Llo[i], road_ids))
print(f"inpainted (car/person) share of pixels: mean {np.mean(inp_frac):.1%}, max {np.max(inp_frac):.1%}", flush=True)
wmap = torch.tensor(np.stack(wmap), device=dev)
imgs = torch.tensor(np.stack(imgs), device=dev)
keep_m = torch.tensor(np.stack(keep_m), device=dev)
sky_m = torch.tensor(np.stack(sky_m), device=dev)
# DA3 depth + confidence at train resolution; depth target valid on static pixels, depth < 70 m, conf above 30th pct
Dt = Fnn.interpolate(torch.tensor(D, device=dev)[:, None], (H, W), mode="bilinear", align_corners=False)[:, 0]
ct = torch.tensor(np.stack([conf[i] > np.percentile(conf[i], 30) for i in range(N)]).astype(np.float32), device=dev)
ct = Fnn.interpolate(ct[:, None], (H, W), mode="nearest")[:, 0] > 0.5
dmask = keep_m & ct & (Dt < 70) & (Dt > 0.5)
cams_t = torch.tensor(cam_c, device=dev)


def backproject(i, mask, stride):
    ys, xs = np.mgrid[0:h:stride, 0:w:stride]
    m = mask[ys, xs]
    z = D[i][ys, xs][m]
    x = (xs[m] - K0[i, 0, 2]) / K0[i, 0, 0] * z
    y = (ys[m] - K0[i, 1, 2]) / K0[i, 1, 1] * z
    pw = (c2w[i] @ np.stack([x, y, z, np.ones_like(z)], 1).T).T[:, :3]
    col = P["image"][i][ys, xs][m].astype(np.float32) / 255
    return pw.astype(np.float32), col.astype(np.float32), (z / K0[i, 0, 0] * stride).astype(np.float32)


# ---------------- up vector from the road plane (RANSAC), as in v1
road_pts = np.concatenate([backproject(i, road_lo[i] & (D[i] < 30) & (D[i] > 2), 4)[0] for i in range(0, N, max(1, N // 40))])
rng = np.random.default_rng(0)
best = None
for _ in range(400):
    s = road_pts[rng.choice(len(road_pts), 3, replace=False)]
    nn_ = np.cross(s[1] - s[0], s[2] - s[0])
    if np.linalg.norm(nn_) < 1e-6:
        continue
    nn_ /= np.linalg.norm(nn_)
    inl = np.abs(road_pts @ nn_ - nn_ @ s[0]) < 0.08
    if best is None or inl.sum() > best[1].sum():
        best = (nn_, inl)
Q = road_pts[best[1]]
c = Q.mean(0)
up = np.linalg.eigh(np.cov((Q - c).T))[1][:, 0]
if (cam_c.mean(0) - c) @ up < 0:
    up = -up
up = up.astype(np.float32)
cam_h = float(np.median((cam_c - c) @ up))
print("camera height above road (DA3 units)", round(cam_h, 2), flush=True)

# ---------------- sky colour model: colour as a linear function of ray elevation, fitted on sky pixels
up_t = torch.tensor(up, device=dev)
ys_, xs_ = torch.meshgrid(torch.arange(H, device=dev, dtype=torch.float32) + 0.5,
                          torch.arange(W, device=dev, dtype=torch.float32) + 0.5, indexing="ij")


def elevation(vm, Kb):
    """sin(elevation) of every pixel ray, (H,W)."""
    Kc = Kb[0]
    d = torch.stack([(xs_ - Kc[0, 2]) / Kc[0, 0], (ys_ - Kc[1, 2]) / Kc[1, 1], torch.ones_like(xs_)], -1)
    R = torch.linalg.inv(vm[0])[:3, :3]
    dw = d @ R.T
    return (dw @ up_t) / dw.norm(dim=-1)


Xs, Ys = [], []
for i in train_ids[::3]:
    e = elevation(viewmats[i:i + 1], Ks[i:i + 1])[sky_m[i]]
    if len(e) > 2000:
        sel = torch.randperm(len(e), device=dev)[:2000]
        Xs.append(e[sel]); Ys.append(imgs[i][sky_m[i]][sel])
if Xs:
    X = torch.cat(Xs); Y = torch.cat(Ys)
    A_ = torch.stack([torch.ones_like(X), X.clamp(0, 0.6)], 1)
    sky_coef = torch.linalg.lstsq(A_, Y).solution          # (2,3)
else:
    sky_coef = torch.tensor([[0.70, 0.78, 0.86], [0.0, 0.0, 0.0]], device=dev)
print("sky model horizon", sky_coef[0].tolist(), "slope", sky_coef[1].tolist(), flush=True)


def sky_bg(vm, Kb):
    e = elevation(vm, Kb).clamp(0, 0.6)
    return (sky_coef[0] + e[..., None] * sky_coef[1]).clamp(0, 1)


# ---------------- seeds: every train frame, static, conf top 70 %, depth < max
pts, cols, scs = [], [], []
for i in train_ids:
    m = ~dyn_m_lo[i] & ~sky_lo[i] & (D[i] < a.max_depth) & (conf[i] > np.percentile(conf[i], 30))
    p, cl, s = backproject(i, m, a.init_stride)
    pts.append(p); cols.append(cl); scs.append(s)
pts, cols, scs = (np.concatenate(v).astype(np.float32) for v in (pts, cols, scs))
if len(pts) > a.max_seed:
    sel = rng.choice(len(pts), a.max_seed, replace=False)
    pts, cols, scs = pts[sel], cols[sel], scs[sel]
print("seed gaussians", len(pts), flush=True)


def inv_sigmoid(x):
    return torch.log(x / (1 - x))


C0 = 0.28209479177387814
params = torch.nn.ParameterDict({
    "means": torch.nn.Parameter(torch.tensor(pts, device=dev)),
    "scales": torch.nn.Parameter(torch.log(torch.tensor(scs, device=dev)[:, None].repeat(1, 3) * 0.6)),
    "quats": torch.nn.Parameter(torch.tensor([[1.0, 0, 0, 0]], device=dev).repeat(len(pts), 1)),
    "opacities": torch.nn.Parameter(inv_sigmoid(torch.full((len(pts),), 0.5, device=dev))),
    "sh0": torch.nn.Parameter(((torch.tensor(cols, device=dev) - 0.5) / C0)[:, None, :]),
    "shN": torch.nn.Parameter(torch.zeros(len(pts), 15, 3, device=dev)),
})
scene_scale = float(np.linalg.norm(cam_c - cam_c.mean(0), axis=1).max()) * 1.1 + 1.0
lrs = {"means": 1.6e-4 * scene_scale, "scales": 5e-3, "quats": 1e-3, "opacities": 5e-2, "sh0": 2.5e-3, "shN": 2.5e-3 / 20}
opts = {k: torch.optim.Adam([params[k]], lr=lrs[k], eps=1e-15) for k in params}
sched = torch.optim.lr_scheduler.ExponentialLR(opts["means"], gamma=0.01 ** (1.0 / a.iters))
strategy = DefaultStrategy(refine_stop_iter=int(a.iters * 0.65), verbose=False)
strategy.check_sanity(params, opts)
state = strategy.initialize_state(scene_scale=scene_scale)
# per-image colour affine (exposure / white balance), identity init, train views only
expo_A = torch.nn.Parameter(torch.eye(3, device=dev).repeat(N, 1, 1))
expo_b = torch.nn.Parameter(torch.zeros(N, 3, device=dev))
opt_expo = torch.optim.Adam([expo_A, expo_b], lr=1e-3)


def render(vm, Kb, sh_deg=3, mode="RGB+ED"):
    colors = torch.cat([params["sh0"], params["shN"]], 1)
    return rasterization(params["means"], Fnn.normalize(params["quats"], dim=-1), torch.exp(params["scales"]),
                         torch.sigmoid(params["opacities"]), colors, vm, Kb, W, H, sh_degree=sh_deg, packed=False,
                         render_mode=mode)


def ssim_map(x, y):
    C1, C2 = 0.01 ** 2, 0.03 ** 2
    mu_x, mu_y = Fnn.avg_pool2d(x, 11, 1, 5), Fnn.avg_pool2d(y, 11, 1, 5)
    sxx = Fnn.avg_pool2d(x * x, 11, 1, 5) - mu_x ** 2
    syy = Fnn.avg_pool2d(y * y, 11, 1, 5) - mu_y ** 2
    sxy = Fnn.avg_pool2d(x * y, 11, 1, 5) - mu_x * mu_y
    return ((2 * mu_x * mu_y + C1) * (2 * sxy + C2)) / ((mu_x ** 2 + mu_y ** 2 + C1) * (sxx + syy + C2))


def photo_loss(rgb, gt, m):
    m3 = m[..., None].float()
    l1 = (torch.abs(rgb - gt) * m3).sum() / (m3.sum() * 3 + 1)
    ss = (ssim_map(rgb.permute(2, 0, 1)[None], gt.permute(2, 0, 1)[None])[0].permute(1, 2, 0) * m3).sum() / (m3.sum() * 3 + 1)
    return 0.8 * l1 + 0.2 * (1 - ss)


def psnr_views(ids):
    ps = []
    with torch.no_grad():
        for i in ids:
            out, _, _ = render(viewmats[i:i + 1], Ks[i:i + 1], mode="RGB")
            m = keep_m[i][..., None].float()
            ps.append(float(-10 * torch.log10(((out[0].clamp(0, 1) - imgs[i]) ** 2 * m).sum() / (m.sum() * 3))))
    return float(np.mean(ps))


# ---------------- camera path helpers
rots = Rot.from_matrix(c2w[:, :3, :3])
slerp = Slerp(np.arange(N), rots)


def pose_at(u, lift=0.0, side=0.0, pitch_deg=0.0, yaw_deg=0.0):
    """w2c at fractional view index u, moved up by lift (m), sideways by side (m, camera right), pitched down."""
    u = float(np.clip(u, 0, N - 1))
    i0 = int(math.floor(u)); i1 = min(i0 + 1, N - 1); f = u - i0
    R = slerp([u]).as_matrix()[0]
    t = c2w[i0, :3, 3] * (1 - f) + c2w[i1, :3, 3] * f
    t = t + up * lift + R[:, 0] * side
    if yaw_deg:
        R = Rot.from_rotvec(up * np.radians(yaw_deg)).as_matrix() @ R
    if pitch_deg:
        R = R @ Rot.from_euler("x", -pitch_deg, degrees=True).as_matrix()
    M = np.eye(4, dtype=np.float32); M[:3, :3] = R; M[:3, 3] = t
    return np.linalg.inv(M).astype(np.float32)


def render_static(vm, Kb):
    out, alpha, _ = render(vm, Kb, mode="RGB")
    img = out[0].clamp(0, 1) + (1 - alpha[0]) * sky_bg(vm, Kb)
    return img.clamp(0, 1), alpha[0, ..., 0]


def to_u8(x):
    return (x.detach().cpu().numpy() * 255).round().clip(0, 255).astype(np.uint8)


def run_difix(din, dref, dout, label):
    torch.cuda.empty_cache()
    t = time.time()
    r = subprocess.run([DIFIX_PY, DIFIX_SCRIPT, din, dref, dout], capture_output=True, text=True)
    tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
    print(f"difix[{label}] rc={r.returncode} {time.time() - t:.0f}s", tail, flush=True)
    return r.returncode == 0


# ---------------- Difix pseudo views (progressive 3D update)
pseudo = []   # list of (viewmat (1,4,4), K (1,3,3), img (H,W,3), mask (H,W))


def make_pseudo(round_k):
    offs = [(1.0, 0.0, 4.0), (0.3, 1.2, 0.0), (0.3, -1.2, 0.0)] if round_k == 0 else \
           [(2.0, 0.0, 8.0), (0.6, 2.4, 2.0), (0.6, -2.4, 2.0), (1.2, 0.0, 0.0)]
    base = f"{gdir}/difix_r{round_k}"
    shutil.rmtree(base, ignore_errors=True)
    for d in ("in", "ref", "out"):
        os.makedirs(f"{base}/{d}")
    meta = {}
    with torch.no_grad():
        for i in [t for t in train_ids if 8 <= t <= N - 9][::a.difix_every]:   # clip ends: too little support, Difix invents
            for j, (lift, side, pitch) in enumerate(offs):
                vm = torch.tensor(pose_at(i, lift, side, pitch), device=dev)[None]
                img, alpha = render_static(vm, Ks[i:i + 1])
                name = f"{i:04d}_{j}.png"
                Image.fromarray(to_u8(img)).save(f"{base}/in/{name}")
                Image.fromarray(to_u8(imgs[i])).save(f"{base}/ref/{name}")
                meta[name] = (vm, i, (alpha > 0.5))
    if not run_difix(f"{base}/in", f"{base}/ref", f"{base}/out", f"round{round_k}"):
        return 0
    n0 = len(pseudo)
    for name, (vm, i, m) in meta.items():
        f = f"{base}/out/{name}"
        if os.path.exists(f):
            im = torch.tensor(np.asarray(Image.open(f).convert("RGB"), np.float32) / 255, device=dev)
            pseudo.append((vm, Ks[i:i + 1], im, m))
    return len(pseudo) - n0


difix_at = [int(x) for x in a.difix_at.split(",") if x.strip()]
info = {}
if not a.render_only:
    t0 = time.time()
    torch.cuda.reset_peak_memory_stats()
    log = []
    for it in range(a.iters):
        if it in difix_at:
            info[f"test_psnr_before_difix_round{difix_at.index(it)}"] = psnr_views(test_ids)
            n_new = make_pseudo(difix_at.index(it))
            print(f"pseudo views +{n_new} (total {len(pseudo)}) at it {it}", flush=True)
        sh_deg = min(3, it // 1000)
        use_pseudo = len(pseudo) > 0 and torch.rand(()) < 0.3
        if use_pseudo:
            vm, Kb, gt, m = pseudo[int(torch.randint(0, len(pseudo), (1,)))]
            out, alpha, inf = render(vm, Kb, sh_deg, mode="RGB")
            strategy.step_pre_backward(params, opts, state, it, inf)
            loss = 0.5 * photo_loss(out[0], gt, m)
        else:
            i = train_ids[int(torch.randint(0, len(train_ids), (1,)))]
            out, alpha, inf = render(viewmats[i:i + 1], Ks[i:i + 1], sh_deg)
            strategy.step_pre_backward(params, opts, state, it, inf)
            rgb = out[0, ..., :3] @ expo_A[i].T + expo_b[i]
            ed = out[0, ..., 3]
            lam_d = 0.3 if it < 5000 else 0.1
            dm = dmask[i]
            dw = wmap[i] * dm
            ldep = (torch.abs(ed - Dt[i]) / Dt[i] * dw).sum() / (dw.sum() + 1)
            loss = photo_loss(rgb, imgs[i], wmap[i]) + lam_d * ldep \
                + 0.1 * (alpha[0, ..., 0] * sky_m[i]).sum() / (sky_m[i].sum() + 1) \
                + 0.01 * ((1 - alpha[0, ..., 0]) * keep_m[i]).mean() \
                + 1e-3 * ((expo_A[i] - torch.eye(3, device=dev)) ** 2).sum()
        sc = torch.exp(params["scales"])
        with torch.no_grad():   # v3: a Gaussian may not be larger than 12 % of its distance to the nearest camera
            dcam = torch.cat([torch.cdist(ch, cams_t).min(1).values for ch in params["means"].detach().split(400_000)])
        loss = loss + 0.05 * torch.relu(sc.max(1).values - 0.12 * dcam).mean() \
            + 0.01 * torch.sigmoid(params["opacities"]).mean() \
            + 0.01 * torch.relu(sc.max(1).values / sc.min(1).values.clamp_min(1e-8) - 10).mean()
        loss.backward()
        for o in opts.values():
            o.step(); o.zero_grad(set_to_none=True)
        opt_expo.step(); opt_expo.zero_grad(set_to_none=True)
        sched.step()
        strategy.step_post_backward(params, opts, state, it, inf, packed=False)
        if it % 500 == 0 or it == a.iters - 1:
            log.append({"it": it, "loss": round(float(loss), 4), "n_gauss": int(len(params["means"])),
                        "pseudo": len(pseudo), "sec": round(time.time() - t0)})
            print("GS4", log[-1], flush=True)
    # final prune: Gaussians hugging a camera centre (classic dashcam floaters) and near-transparent ones
    with torch.no_grad():
        cams = torch.tensor(cam_c, device=dev)
        dmin = torch.cat([torch.cdist(ch, cams).min(1).values for ch in params["means"].split(200_000)])
        keep = (dmin > 0.8) & (torch.sigmoid(params["opacities"]) > 0.03) & (torch.exp(params["scales"]).max(1).values < 0.4 * dmin)
        print("prune", int((~keep).sum()), "of", len(keep), flush=True)
        for k in list(params.keys()):
            params[k] = torch.nn.Parameter(params[k][keep])
    info.update({"test_psnr_final": psnr_views(test_ids), "train_psnr_final": psnr_views(train_ids[::4])})
    with torch.no_grad():
        FD, FA = [], []
        for i in range(N):
            out, alpha, _ = render(viewmats[i:i + 1], Ks[i:i + 1], mode="RGB+ED")
            FD.append(Fnn.interpolate(out[..., 3][None], (h, w), mode="bilinear", align_corners=False)[0, 0].cpu().numpy())
            FA.append(Fnn.interpolate(alpha[..., 0][None], (h, w), mode="bilinear", align_corners=False)[0, 0].cpu().numpy())
        np.savez_compressed(f"{gdir}/fused_depth.npz", depth=np.stack(FD).astype(np.float16), alpha=np.stack(FA).astype(np.float16))
        print("wrote fused_depth.npz", flush=True)
    train = {"iters": a.iters, "width": W, "height": H, "n_views": N, "n_train": len(train_ids), "n_test": len(test_ids),
             "n_pseudo": len(pseudo), "n_gauss": int(len(params["means"])), "seconds": round(time.time() - t0),
             "peak_gib": round(torch.cuda.max_memory_allocated() / 2**30, 2), **info, "log": log}
    json.dump(train, open(f"{gdir}/train.json", "w"), indent=1)
    torch.save({k: v.detach().cpu() for k, v in params.items()}, f"{gdir}/params.pt")
    print("GS4 TRAIN DONE", {k: v for k, v in train.items() if k != "log"}, flush=True)
else:
    sd = torch.load(f"{gdir}/params.pt")
    for k in list(params.keys()):
        params[k] = torch.nn.Parameter(sd[k].to(dev))

# ---------------- export .ply (3DGS layout)
from plyfile import PlyData, PlyElement
with torch.no_grad():
    xyz = params["means"].cpu().numpy()
    arr = np.concatenate([xyz, np.zeros_like(xyz), params["sh0"][:, 0, :].cpu().numpy(),
                          params["shN"].transpose(1, 2).reshape(len(xyz), -1).cpu().numpy(),
                          params["opacities"][:, None].cpu().numpy(), params["scales"].cpu().numpy(),
                          Fnn.normalize(params["quats"], dim=-1).cpu().numpy()], 1).astype(np.float32)
names = ["x", "y", "z", "nx", "ny", "nz"] + [f"f_dc_{j}" for j in range(3)] + [f"f_rest_{j}" for j in range(45)] + \
        ["opacity"] + [f"scale_{j}" for j in range(3)] + [f"rot_{j}" for j in range(4)]
el = np.empty(len(arr), dtype=[(nm, "f4") for nm in names])
for j, nm in enumerate(names):
    el[nm] = arr[:, j]
PlyData([PlyElement.describe(el, "vertex")]).write(f"{gdir}/splat.ply")
print("wrote splat.ply", len(arr), flush=True)

# ---------------- videos (static street, no traffic), 25 fps, then a Difix post-pass per video
SUBI = max(1, int(round(25 / fps_in)))
us = np.linspace(0, N - 1, (N - 1) * SUBI + 1)
period = 6.0 * fps_in   # sweep: one side-to-side cycle per 6 s of input
paths = {
    "drive": lambda u: pose_at(u),
    "raised": lambda u: pose_at(u, 1.5, 0.0, 6.0),
    "sweep": lambda u: pose_at(u, 0.6, 1.6 * math.sin(2 * math.pi * u / period), 2.0, 6.0 * math.sin(2 * math.pi * u / period + 1.0)),
    "high": lambda u: pose_at(u, 4.0, 0.0, 16.0),
}
paths = {k: v for k, v in paths.items() if k in a.paths.split(",")}
with torch.no_grad():
    for name, fn in paths.items():
        fdir = f"{gdir}/renders/{name}_frames"
        rdir = f"{gdir}/renders/{name}_refs"
        shutil.rmtree(fdir, ignore_errors=True); shutil.rmtree(rdir, ignore_errors=True)
        os.makedirs(fdir); os.makedirs(rdir)
        wr = iio.get_writer(f"{gdir}/renders/{name}.mp4", fps=25, quality=8, macro_block_size=4)
        for k, u in enumerate(us):
            vm = torch.tensor(fn(u), device=dev)[None]
            j = int(round(u))
            img, _ = render_static(vm, Ks[j:j + 1])
            im8 = to_u8(img)
            wr.append_data(im8)
            if a.post:
                Image.fromarray(im8).save(f"{fdir}/{k:05d}.png")
                Image.fromarray(to_u8(imgs[j])).save(f"{rdir}/{k:05d}.png")
        wr.close()
        print("rendered", name, len(us), "frames", flush=True)
    # stills at three points: real frame | v2 raw | (v2 Difix added below)
    for i in (N // 4, N // 2, 3 * N // 4):
        for name in [n for n in ("drive", "raised", "high", "sweep") if n in paths]:
            img, _ = render_static(torch.tensor(paths[name](i), device=dev)[None], Ks[i:i + 1])
            Image.fromarray(to_u8(img)).save(f"{gdir}/stills/{name}_{i:03d}.png")
        Image.fromarray(to_u8(imgs[i])).save(f"{gdir}/stills/real_{i:03d}.png")
    # held-out view check images: real | render
    for i in test_ids[len(test_ids) // 2: len(test_ids) // 2 + 2]:
        img, _ = render_static(viewmats[i:i + 1], Ks[i:i + 1])
        Image.fromarray(np.concatenate([to_u8(imgs[i]), to_u8(img)], 1)).save(f"{gdir}/stills/heldout_{i:03d}.png")

del params, opts, state, imgs
torch.cuda.empty_cache()
if a.post:
    for name in paths:
        fdir, rdir, odir = (f"{gdir}/renders/{name}_{s}" for s in ("frames", "refs", "difix"))
        if run_difix(fdir, rdir, odir, f"post-{name}"):
            wr = iio.get_writer(f"{gdir}/renders/{name}_difix.mp4", fps=25, quality=8, macro_block_size=4)
            for f in sorted(glob.glob(f"{odir}/*.png")):
                wr.append_data(np.asarray(Image.open(f).convert("RGB")))
            wr.close()
            print("rendered", name, "_difix", flush=True)
            for i in (N // 4, N // 2, 3 * N // 4):
                k = int(np.argmin(np.abs(us - i)))
                if os.path.exists(f"{odir}/{k:05d}.png") and name != "sweep":
                    shutil.copy(f"{odir}/{k:05d}.png", f"{gdir}/stills/{name}_{i:03d}_difix.png")
        shutil.rmtree(fdir, ignore_errors=True); shutil.rmtree(rdir, ignore_errors=True)
sdir = f"{gdir}/stills"
for d in ("dfx_in", "dfx_ref", "dfx_out"):
    os.makedirs(f"{sdir}/{d}", exist_ok=True)
for f in glob.glob(f"{sdir}/raised_*.png") + glob.glob(f"{sdir}/high_*.png") + glob.glob(f"{sdir}/sweep_*.png"):
    b = os.path.basename(f)
    if "difix" in b:
        continue
    shutil.copy(f, f"{sdir}/dfx_in/{b}")
    shutil.copy(f"{sdir}/real_{b.split('_')[1]}", f"{sdir}/dfx_ref/{b}")
if run_difix(f"{sdir}/dfx_in", f"{sdir}/dfx_ref", f"{sdir}/dfx_out", "stills"):
    for f in glob.glob(f"{sdir}/dfx_out/*.png"):
        shutil.copy(f, f"{sdir}/" + os.path.basename(f).replace(".png", "_difix.png"))
print("GS4 ALL DONE", flush=True)
