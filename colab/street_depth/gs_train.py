"""Colab VM: static 3D Gaussian splat of the street from DA3 poses + metric depth, dynamic objects masked out,
plus a time-indexed dynamic layer (cars/people re-inserted per frame from DA3 depth) for 4D fly-through renders.

usage: python gs_train.py --tag F_station [--iters 7000] [--width 960]
inputs : /content/out4d/<tag>/da3_pred.npz, run.json, frames/*.jpg ; /content/masks/<clip>/seg.npz (Mapillary labels @10 fps)
outputs: /content/out4d/<tag>/gs/ splat.ply, train.json, renders/{drive,drone,topdown}.mp4, topdown.png, world.json
"""
import argparse, glob, json, math, os, time
import numpy as np
import torch
import torch.nn.functional as Fnn
from PIL import Image
from gsplat import rasterization
from gsplat.strategy import DefaultStrategy

ap = argparse.ArgumentParser()
ap.add_argument("--tag", default="F_station")
ap.add_argument("--iters", type=int, default=7000)
ap.add_argument("--width", type=int, default=960)
ap.add_argument("--init-stride", type=int, default=4, help="pixel stride when seeding Gaussians from depth")
ap.add_argument("--max-depth", type=float, default=80.0)
ap.add_argument("--render-only", action="store_true")
a = ap.parse_args()
dev = "cuda"
root = f"/content/out4d/{a.tag}"
gdir = f"{root}/gs"
os.makedirs(f"{gdir}/renders", exist_ok=True)
run = json.load(open(f"{root}/run.json"))
P = np.load(f"{root}/da3_pred.npz")
D = P["depth"].astype(np.float32)          # (N,h,w) metric
conf = P["conf"].astype(np.float32)
E = P["exts"].astype(np.float32)           # (N,3,4) w2c
K0 = P["ixts"].astype(np.float32)          # (N,3,3) at DA3 resolution
src = P["src_idx"]
N, h, w = D.shape
clip = "F" if run["clip"].startswith("F_") else "B"

# --- masks: Mapillary labels from the nearest 10-fps seg frame, resized to DA3 res and to train res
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
    L = Image.fromarray(sg["labels"][k].astype(np.uint16)).resize((hw[1], hw[0]), Image.NEAREST)
    return np.asarray(L)


def dilate(m, r):
    t = torch.from_numpy(m.astype(np.float32))[None, None]
    return (Fnn.max_pool2d(t, 2 * r + 1, 1, r)[0, 0] > 0).numpy()


# --- training images at --width
frames = sorted(glob.glob(f"{root}/frames/*.jpg"))
assert len(frames) == N, (len(frames), N)
W = a.width
H = int(round(Image.open(frames[0]).height * W / Image.open(frames[0]).width / 2)) * 2
sx, sy = W / w, H / h
imgs, keep_m, dyn_m_lo, sky_lo, road_lo = [], [], [], [], []
for i in range(N):
    im = np.asarray(Image.open(frames[i]).convert("RGB").resize((W, H), Image.BICUBIC), np.float32) / 255
    imgs.append(im)
    L = labels_at(i, (H, W))
    dyn = dilate(np.isin(L, dyn_ids), 4)
    sky = np.isin(L, sky_ids)
    keep_m.append(~dyn & ~sky)
    Ll = labels_at(i, (h, w))
    dyn_m_lo.append(dilate(np.isin(Ll, dyn_ids), 1))
    sky_lo.append(np.isin(Ll, sky_ids))
    road_lo.append(np.isin(Ll, road_ids))
imgs = torch.tensor(np.stack(imgs), device=dev)
keep_m = torch.tensor(np.stack(keep_m), device=dev)
K = K0.copy()
K[:, 0, :] *= sx
K[:, 1, :] *= sy
Ks = torch.tensor(K, device=dev)
w2c = np.tile(np.eye(4, dtype=np.float32), (N, 1, 1))
w2c[:, :3, :4] = E
viewmats = torch.tensor(w2c, device=dev)
c2w = np.linalg.inv(w2c)


def backproject(i, mask, stride):
    ys, xs = np.mgrid[0:h:stride, 0:w:stride]
    m = mask[ys, xs]
    z = D[i][ys, xs][m]
    x = (xs[m] - K0[i, 0, 2]) / K0[i, 0, 0] * z
    y = (ys[m] - K0[i, 1, 2]) / K0[i, 1, 1] * z
    pc = np.stack([x, y, z, np.ones_like(z)], 1)
    pw = (c2w[i] @ pc.T).T[:, :3]
    col = P["image"][i][ys, xs][m].astype(np.float32) / 255
    scale = z / K0[i, 0, 0] * stride  # footprint of one seeded pixel block
    return pw.astype(np.float32), col.astype(np.float32), scale.astype(np.float32)


# --- world frame: ground plane from road pixels of all frames (for drone / top-down cameras and the width measure)
road_pts = []
for i in range(0, N, max(1, N // 40)):
    m = road_lo[i] & (D[i] < 30) & (D[i] > 2)
    p, _, _ = backproject(i, m, 4)
    road_pts.append(p)
road_pts = np.concatenate(road_pts)
rng = np.random.default_rng(0)
best = None
for _ in range(400):
    s = road_pts[rng.choice(len(road_pts), 3, replace=False)]
    n = np.cross(s[1] - s[0], s[2] - s[0])
    if np.linalg.norm(n) < 1e-6:
        continue
    n /= np.linalg.norm(n)
    d = -n @ s[0]
    inl = np.abs(road_pts @ n + d) < 0.08
    if best is None or inl.sum() > best[2].sum():
        best = (n, d, inl)
Q = road_pts[best[2]]
c = Q.mean(0)
n = np.linalg.eigh(np.cov((Q - c).T))[1][:, 0]
cam_c = c2w[:, :3, 3]
if (cam_c.mean(0) - c) @ n < 0:
    n = -n  # n points from the road towards the cameras = up
d = -n @ c
fwd = cam_c[-1] - cam_c[0]
fwd -= (fwd @ n) * n
fwd /= np.linalg.norm(fwd)
right = np.cross(fwd, n)
world = {"up": n.tolist(), "d": float(d), "fwd": fwd.tolist(), "right": right.tolist(),
         "cam_height_m": float(np.median(cam_c @ n + d)), "road_inlier_frac": float(best[2].mean()),
         "path_length_m": float(np.linalg.norm(np.diff(cam_c, axis=0), axis=1).sum())}
json.dump(world, open(f"{gdir}/world.json", "w"), indent=1)
print("world", world, flush=True)

# --- seed Gaussians: static points (not dynamic, not sky, conf top 70%, depth < max) from every 2nd frame
pts, cols, scs = [], [], []
for i in range(0, N, 2):
    m = ~dyn_m_lo[i] & ~sky_lo[i] & (D[i] < a.max_depth) & (conf[i] > np.percentile(conf[i], 30))
    p, cl, s = backproject(i, m, a.init_stride)
    pts.append(p); cols.append(cl); scs.append(s)
pts, cols, scs = (np.concatenate(v).astype(np.float32) for v in (pts, cols, scs))
print("seed gaussians", len(pts), flush=True)


def inv_sigmoid(x):
    return torch.log(x / (1 - x))


C0 = 0.28209479177387814
params = torch.nn.ParameterDict({
    "means": torch.nn.Parameter(torch.tensor(pts, device=dev)),
    "scales": torch.nn.Parameter(torch.log(torch.tensor(scs, device=dev)[:, None].repeat(1, 3) * 0.6)),
    "quats": torch.nn.Parameter(torch.tensor([[1.0, 0, 0, 0]], device=dev).repeat(len(pts), 1)),
    "opacities": torch.nn.Parameter(inv_sigmoid(torch.full((len(pts),), 0.6, device=dev))),
    "sh0": torch.nn.Parameter(((torch.tensor(cols, device=dev) - 0.5) / C0)[:, None, :]),
    "shN": torch.nn.Parameter(torch.zeros(len(pts), 15, 3, device=dev)),
})
scene_scale = float(np.linalg.norm(cam_c - cam_c.mean(0), axis=1).max()) * 1.1 + 1.0
lrs = {"means": 1.6e-4 * scene_scale, "scales": 5e-3, "quats": 1e-3, "opacities": 5e-2, "sh0": 2.5e-3, "shN": 2.5e-3 / 20}
opts = {k: torch.optim.Adam([params[k]], lr=lrs[k], eps=1e-15) for k in params}
sched = torch.optim.lr_scheduler.ExponentialLR(opts["means"], gamma=0.01 ** (1.0 / a.iters))
strategy = DefaultStrategy(refine_stop_iter=int(a.iters * 0.6), verbose=False)
strategy.check_sanity(params, opts)
state = strategy.initialize_state(scene_scale=scene_scale)


def render(vm, Kb, Wr, Hr, sh_deg=3, bg=None):
    colors = torch.cat([params["sh0"], params["shN"]], 1)
    out, alpha, info = rasterization(params["means"], torch.nn.functional.normalize(params["quats"], dim=-1),
                                     torch.exp(params["scales"]), torch.sigmoid(params["opacities"]), colors,
                                     vm, Kb, Wr, Hr, sh_degree=sh_deg, packed=False,
                                     backgrounds=bg, render_mode="RGB+ED")
    return out, alpha, info


def ssim(x, y):
    C1, C2 = 0.01 ** 2, 0.03 ** 2
    mu_x, mu_y = Fnn.avg_pool2d(x, 11, 1, 5), Fnn.avg_pool2d(y, 11, 1, 5)
    sxx = Fnn.avg_pool2d(x * x, 11, 1, 5) - mu_x ** 2
    syy = Fnn.avg_pool2d(y * y, 11, 1, 5) - mu_y ** 2
    sxy = Fnn.avg_pool2d(x * y, 11, 1, 5) - mu_x * mu_y
    return ((2 * mu_x * mu_y + C1) * (2 * sxy + C2)) / ((mu_x ** 2 + mu_y ** 2 + C1) * (sxx + syy + C2))


if not a.render_only:
    t0 = time.time()
    torch.cuda.reset_peak_memory_stats()
    log = []
    for it in range(a.iters):
        i = int(torch.randint(0, N, (1,)))
        sh_deg = min(3, it // 1000)
        out, alpha, info = render(viewmats[i:i + 1], Ks[i:i + 1], W, H, sh_deg)
        strategy.step_pre_backward(params, opts, state, it, info)
        rgb = out[0, ..., :3]
        m = keep_m[i][..., None].float()
        gt = imgs[i]
        l1 = (torch.abs(rgb - gt) * m).sum() / (m.sum() * 3 + 1)
        ss = (ssim(rgb.permute(2, 0, 1)[None], gt.permute(2, 0, 1)[None])[0].permute(1, 2, 0) * m).sum() / (m.sum() * 3 + 1)
        # alpha should be ~1 on static pixels (no holes), ~free elsewhere
        loss = 0.8 * l1 + 0.2 * (1 - ss) + 0.01 * ((1 - alpha[0, ..., 0]) * keep_m[i]).mean()
        loss.backward()
        for o in opts.values():
            o.step(); o.zero_grad(set_to_none=True)
        sched.step()
        strategy.step_post_backward(params, opts, state, it, info, packed=False)
        if it % 500 == 0 or it == a.iters - 1:
            with torch.no_grad():
                psnr = -10 * torch.log10(((rgb - gt) ** 2 * m).sum() / (m.sum() * 3))
            log.append({"it": it, "loss": float(loss), "psnr_masked": float(psnr), "n_gauss": int(len(params["means"])),
                        "sec": round(time.time() - t0)})
            print("GS", log[-1], flush=True)
    # held-out style check: masked PSNR on every frame (all frames were trained on; this is fit quality, not novel-view)
    ps = []
    with torch.no_grad():
        for i in range(N):
            out, _, _ = render(viewmats[i:i + 1], Ks[i:i + 1], W, H)
            m = keep_m[i][..., None].float()
            ps.append(float(-10 * torch.log10(((out[0, ..., :3] - imgs[i]) ** 2 * m).sum() / (m.sum() * 3))))
    train = {"iters": a.iters, "width": W, "height": H, "n_views": N, "n_gauss": int(len(params["means"])),
             "seconds": round(time.time() - t0), "peak_gib": round(torch.cuda.max_memory_allocated() / 2**30, 2),
             "psnr_masked_mean": float(np.mean(ps)), "log": log}
    json.dump(train, open(f"{gdir}/train.json", "w"), indent=1)
    torch.save({k: v.detach().cpu() for k, v in params.items()}, f"{gdir}/params.pt")
    print("GS TRAIN DONE", {k: v for k, v in train.items() if k != "log"}, flush=True)
else:
    sd = torch.load(f"{gdir}/params.pt")
    for k in params:
        params[k] = torch.nn.Parameter(sd[k].to(dev))

# --- export .ply (standard 3DGS layout, opens in SuperSplat)
from plyfile import PlyData, PlyElement
with torch.no_grad():
    xyz = params["means"].cpu().numpy()
    f_dc = params["sh0"][:, 0, :].cpu().numpy()
    f_rest = params["shN"].transpose(1, 2).reshape(len(xyz), -1).cpu().numpy()
    op = params["opacities"][:, None].cpu().numpy()
    sc = params["scales"].cpu().numpy()
    rq = torch.nn.functional.normalize(params["quats"], dim=-1).cpu().numpy()
names = ["x", "y", "z", "nx", "ny", "nz"] + [f"f_dc_{j}" for j in range(3)] + [f"f_rest_{j}" for j in range(45)] + \
        ["opacity"] + [f"scale_{j}" for j in range(3)] + [f"rot_{j}" for j in range(4)]
arr = np.concatenate([xyz, np.zeros_like(xyz), f_dc, f_rest, op, sc, rq], 1).astype(np.float32)
el = np.empty(len(arr), dtype=[(nm, "f4") for nm in names])
for j, nm in enumerate(names):
    el[nm] = arr[:, j]
PlyData([PlyElement.describe(el, "vertex")]).write(f"{gdir}/splat.ply")
print("wrote splat.ply", len(arr), flush=True)

# --- dynamic layer: per input frame, vehicles/people back-projected from DA3 depth (time-indexed point splats)
dyn_layers = []
for i in range(N):
    m = dyn_m_lo[i] & (D[i] < 60)
    p, cl, s = backproject(i, m, 2)
    dyn_layers.append((torch.tensor(p, device=dev), torch.tensor(cl, device=dev), torch.tensor(s * 0.7, device=dev)))


def render_frame(vm, Kb, Wr, Hr, t_frame=None, sky=(0.62, 0.74, 0.88)):
    colors = torch.cat([params["sh0"], params["shN"]], 1)
    means, quats = params["means"], torch.nn.functional.normalize(params["quats"], dim=-1)
    scales, ops = torch.exp(params["scales"]), torch.sigmoid(params["opacities"])
    if t_frame is not None:
        p, cl, s = dyn_layers[t_frame]
        if len(p):
            means = torch.cat([means, p])
            quats = torch.cat([quats, torch.tensor([[1.0, 0, 0, 0]], device=dev).repeat(len(p), 1)])
            scales = torch.cat([scales, s[:, None].repeat(1, 3)])
            ops = torch.cat([ops, torch.full((len(p),), 0.95, device=dev)])
            dc = ((cl - 0.5) / C0)[:, None, :]
            colors = torch.cat([colors, torch.cat([dc, torch.zeros(len(p), 15, 3, device=dev)], 1)])
    out, alpha, _ = rasterization(means, quats, scales, ops, colors, vm, Kb, Wr, Hr, sh_degree=3)
    img = out[0] + (1 - alpha[0]) * torch.tensor(sky, device=dev)  # composite over a flat sky colour
    return (img.clamp(0, 1).cpu().numpy() * 255).astype(np.uint8)


import imageio.v2 as iio


def look_at(eye, target, up):
    z = target - eye; z /= np.linalg.norm(z)
    x = np.cross(z, up); x /= np.linalg.norm(x)   # OpenCV: x right, y down, z forward (up = -y)
    y = np.cross(z, x)
    R = np.stack([x, y, z])
    M = np.eye(4, dtype=np.float32); M[:3, :3] = R; M[:3, 3] = -R @ eye
    return M


def smooth_path(pts, k=9):
    ker = np.ones(k) / k
    pad = np.pad(pts, ((k // 2, k // 2), (0, 0)), mode="edge")
    return np.stack([np.convolve(pad[:, j], ker, "valid") for j in range(3)], 1)


up = n
cam_s = smooth_path(cam_c)
dir_s = smooth_path(c2w[:, :3, 2])
Kr = np.array([[K[0, 0, 0], 0, W / 2], [0, K[0, 1, 1], H / 2], [0, 0, 1]], np.float32)
Krt = torch.tensor(Kr, device=dev)[None]
SUB = 3  # interpolated frames per input frame -> smooth 12 fps-equivalent motion


def interp(arr, u):
    i0 = int(math.floor(u)); i1 = min(i0 + 1, len(arr) - 1); f = u - i0
    return arr[i0] * (1 - f) + arr[i1] * f


from scipy.spatial.transform import Rotation as Rot, Slerp
SUBI = 8  # in-between frames per pair of input views: 3 fps input -> 24 fps output
rots = Rot.from_matrix(c2w[:, :3, :3])
slerp = Slerp(np.arange(N), rots)


def pose_at(u, lift=0.0, side=0.0, pitch_deg=0.0):
    i0 = int(math.floor(u)); i1 = min(i0 + 1, N - 1); f = u - i0
    R = slerp([min(u, N - 1)]).as_matrix()[0]
    t = c2w[i0, :3, 3] * (1 - f) + c2w[i1, :3, 3] * f
    t = t + up * lift + R[:, 0] * side
    if pitch_deg:
        R = R @ Rot.from_euler("x", -pitch_deg, degrees=True).as_matrix()  # look down by pitch_deg
    M = np.eye(4, dtype=np.float32); M[:3, :3] = R; M[:3, 3] = t
    return np.linalg.inv(M).astype(np.float32)


with torch.no_grad():
    for name, lift, side, pitch in (("drive", 0.0, 0.0, 0.0), ("raised", 1.5, 0.0, 6.0)):
        wr = iio.get_writer(f"{gdir}/renders/{name}.mp4", fps=24, quality=8, macro_block_size=4)
        for u in np.linspace(0, N - 1, (N - 1) * SUBI + 1):
            vm = torch.tensor(pose_at(u, lift, side, pitch), device=dev)[None]
            k = int(round(u))
            wr.append_data(render_frame(vm, Ks[k:k + 1], W, H, t_frame=k))
        wr.close()
        print("rendered", name, flush=True)
    # sanity: render exactly at three training views next to the real frame
    for i in (N // 4, N // 2, 3 * N // 4):
        r_ = render_frame(viewmats[i:i + 1], Ks[i:i + 1], W, H, t_frame=i)
        g_ = (imgs[i].cpu().numpy() * 255).astype(np.uint8)
        Image.fromarray(np.concatenate([g_, r_], 1)).save(f"{gdir}/renders/trainview_{i:03d}.png")
    # top-down: camera high above the middle of the path looking straight down, long focal (near-orthographic)
    mid = cam_s[len(cam_s) // 2]
    span = world["path_length_m"] * 1.1 + 20
    alt = 400.0
    Wt, Ht = 1600, 900
    ft = alt * Wt / span
    Kt = torch.tensor([[[ft, 0, Wt / 2], [0, ft, Ht / 2], [0, 0, 1]]], dtype=torch.float32, device=dev)
    eye = mid + up * alt
    M = look_at(eye, mid - up * 0.0 + 0 * fwd, fwd)  # view down; image 'up' aligned with driving direction
    z = -up; x = right; y = np.cross(z, x)
    R = np.stack([x, y, z]); M = np.eye(4, dtype=np.float32); M[:3, :3] = R; M[:3, 3] = -R @ eye
    td = render_frame(torch.tensor(M, device=dev)[None], Kt, Wt, Ht, sky=(0, 0, 0))
    Image.fromarray(td).save(f"{gdir}/topdown.png")
    json.dump({"m_per_px": span / Wt, "alt": alt, "f_px": ft, "W": Wt, "H": Ht, "center": mid.tolist(),
               "x_axis_right": right.tolist(), "y_axis": y.tolist()}, open(f"{gdir}/topdown.json", "w"), indent=1)
    print("rendered topdown m/px", span / Wt, flush=True)
print("GS ALL DONE", flush=True)
