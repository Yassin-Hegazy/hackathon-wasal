"""Concept A in 3D: a signalised refuge crossing + protected scooter lane, built as Gaussians on the fitted road of the
v5 street splat (South 90th, eastbound, just before Narges station), rendered before / after along the dashcam path.

    python concept3d.py --root /content/c3d --u-cross 74 [--stills-only]

Inputs in --root: splat.ply (gs_train_v4 export), da3_pred.npz, run.json, splat_geo.py next to this file.
Outputs in --root/out: concept_<path>.mp4 (today | proposed, side by side), stills/<path>_<u>_{before,after}.png,
splat_concept.ply, concept3d.json (geometry used).

What is built, in the road frame of view u_cross (x = metres to the right of the camera, y = metres ahead, z = up):
  * crossing   zebra bars 0.5 m wide every 1.0 m across the carriageway (x -8.6..+6.6), 4 m deep, on a road-coloured
               base; a stop line 3 m before it
  * refuge     raised concrete island in the median, x -10.8..-8.8, 8 m long, 0.18 m high, yellow-painted curbs,
               two yellow bollards
  * signals    two 4.5 m poles (right curb and refuge) with a HAWK head (two red lamps over one amber) facing traffic
  * scooter    green lane 2 m wide along the right curb (x +4.5..+6.5) from 40 m before to 25 m after the crossing,
               a white edge line and white/orange delineator posts every 2.5 m
This is a procedural mock-up placed on an AI reconstruction, not a design drawing: every output is labelled so.
"""
import argparse, json, math, os, sys

import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as Rot, Slerp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splat_geo import C0, cameras, load_ply, road_frame, save_ply  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--root", default="/content/c3d")
ap.add_argument("--u-cross", type=float, default=74.0)
ap.add_argument("--cam-h", type=float, default=0.0, help="camera height above road (m); 0 = measure locally")
ap.add_argument("--z-lift", type=float, default=0.03, help="paint height above the measured road (m)")
ap.add_argument("--x-left", type=float, default=-8.6)
ap.add_argument("--x-right", type=float, default=6.6)
ap.add_argument("--u-from", type=float, default=40.0)
ap.add_argument("--u-to", type=float, default=86.0)
ap.add_argument("--stills-only", action="store_true")
ap.add_argument("--frames", default="", help="comma list of paths: write unlabelled before/after/ref PNGs and exit")
ap.add_argument("--u-step", type=float, default=0.2)
ap.add_argument("--cams-out", default="", help="write cameras of every path (npz) + out/splat_concept.ply and exit")
ap.add_argument("--width", type=int, default=960)
ap.add_argument("--ar", action="store_true",
                help="composite the concept onto the real (AI-inpainted) dashcam frames instead of splat renders")
ap.add_argument("--pp-dir", default="/content/inp/F/pp/frames/frames", help="ProPainter frames, 10 fps, k -> view u = k/2")
ap.add_argument("--raw-dir", default="/content/inp/F/frames", help="the same frames before inpainting")
a = ap.parse_args()
dev = "cuda"
OUT = f"{a.root}/out"
os.makedirs(f"{OUT}/stills", exist_ok=True)

G = load_ply(f"{a.root}/splat.ply")
c2w = cameras(f"{a.root}/da3_pred.npz")
P = np.load(f"{a.root}/da3_pred.npz")
N = len(c2w)
RF = road_frame(G, c2w)
up = RF["up"]
cam = c2w[:, :3, 3]
uc = a.u_cross
ic = int(round(uc))

# ---- local camera height: opaque Gaussians 0.6-3 m under the path around the crossing
X = G["means"].astype(np.float64)
op = 1 / (1 + np.exp(-G["opacity"]))
win = np.arange(max(0, ic - 8), min(N, ic + 9))
hc = cam[win] - np.outer(cam[win] @ up, up)
hX = X - np.outer(X @ up, up)
dist, j = cKDTree(hc).query(hX)
below = (cam[win][j] - X) @ up
m = (op > 0.5) & (dist < 3.0) & (below > 0.6) & (below < 3.0)
H_meas = float(np.median(below[m])) if m.sum() > 30 else RF["cam_h"]
H = a.cam_h or H_meas
print(f"road: global cam_h {RF['cam_h']:.2f}, local {H_meas:.2f} from {int(m.sum())} Gaussians -> using {H:.2f}", flush=True)


def frame_at(u):
    """(origin on the road, forward, right) at fractional view u."""
    u = float(np.clip(u, 0, N - 1)); i0 = int(math.floor(u)); i1 = min(i0 + 1, N - 1); t = u - i0
    c = cam[i0] * (1 - t) + cam[i1] * t
    fw = RF["f"][i0] * (1 - t) + RF["f"][i1] * t
    fw /= np.linalg.norm(fw)
    return c - up * H, fw, np.cross(fw, up)


O, F, Rr = frame_at(uc)
ROT_FLAT = np.stack([Rr, F, up], 1)          # columns: local x, y, z of a flat Gaussian


def quat_of(Rm):
    q = Rot.from_matrix(Rm).as_quat()          # x, y, z, w
    return np.array([q[3], q[0], q[1], q[2]], np.float32)


Q_FLAT = quat_of(ROT_FLAT)
parts = []   # (means, rgb, scales(log-free metres), quats, opacity)


def add(pts, rgb, sc, quat=None, opac=0.98):
    pts = np.asarray(pts, np.float64).reshape(-1, 3)
    n = len(pts)
    rgb = np.broadcast_to(np.asarray(rgb, np.float32), (n, 3))
    sc = np.broadcast_to(np.asarray(sc, np.float32), (n, 3))
    q = np.broadcast_to(Q_FLAT if quat is None else quat, (n, 4))
    parts.append((pts, rgb.copy(), sc.copy(), q.copy(), np.full(n, opac, np.float32)))


def local(x, y, z, o=O, f=F, r=Rr):
    x, y, z = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float), np.asarray(z, float))
    return o + x[..., None] * r + y[..., None] * f + z[..., None] * up


def flat_rect(x0, x1, y0, y1, z, rgb, sp=0.07):
    xs = np.arange(x0 + sp / 2, x1, sp); ys = np.arange(y0 + sp / 2, y1, sp)
    gx, gy = np.meshgrid(xs, ys)
    add(local(gx.ravel(), gy.ravel(), z), rgb, (sp * 0.75, sp * 0.75, 0.008))


def box(x0, x1, y0, y1, z0, z1, rgb, side_rgb=None, sp=0.06):
    flat_rect(x0, x1, y0, y1, z1, rgb, sp)
    s = sp * 0.7
    for xv in (x0, x1):
        ys, zs = np.meshgrid(np.arange(y0, y1 + 1e-6, sp), np.arange(z0, z1 + 1e-6, sp))
        add(local(np.full(ys.size, xv), ys.ravel(), zs.ravel()), side_rgb or rgb, (s, s, s))
    for yv in (y0, y1):
        xs, zs = np.meshgrid(np.arange(x0, x1 + 1e-6, sp), np.arange(z0, z1 + 1e-6, sp))
        add(local(xs.ravel(), np.full(xs.size, yv), zs.ravel()), side_rgb or rgb, (s, s, s))


def pole(x, y, z0, z1, rgb, rad=0.07, bands=None):
    zs = np.arange(z0, z1, 0.04)
    ang = np.linspace(0, 2 * np.pi, 10, endpoint=False)
    gz, ga = np.meshgrid(zs, ang)
    pts = local(x + rad * np.cos(ga).ravel(), y + rad * np.sin(ga).ravel(), gz.ravel())
    cols = np.tile(np.asarray(rgb, np.float32), (len(pts), 1))
    if bands:
        for (b0, b1, bc) in bands:
            sel = (gz.ravel() >= b0) & (gz.ravel() < b1)
            cols[sel] = bc
    parts.append((pts, cols, np.full((len(pts), 3), 0.035, np.float32), np.tile(Q_FLAT, (len(pts), 1)),
                  np.full(len(pts), 0.99, np.float32)))


def disc_facing_back(x, y, z, rad, rgb):
    """A lamp disc in the (x, z) plane at depth y, facing approaching traffic (-y)."""
    rr = np.arange(0, rad, 0.025); aa = np.linspace(0, 2 * np.pi, 24, endpoint=False)
    gr, ga = np.meshgrid(rr, aa)
    add(local(x + (gr * np.cos(ga)).ravel(), np.full(gr.size, y), z + (gr * np.sin(ga)).ravel()), rgb,
        (0.022, 0.022, 0.022))


# ---- road colour near the crossing (median of opaque Gaussians on the road there), for the crossing's base
loc = X - O
lx, ly, lz = loc @ Rr, loc @ F, loc @ up
near = (op > 0.5) & (np.abs(lz) < 0.25) & (lx > a.x_left) & (lx < a.x_right) & (np.abs(ly) < 12)
road_rgb = np.clip(np.median(G["sh0"][near] * C0 + 0.5, 0), 0, 1) if near.sum() > 20 else np.array([0.42, 0.42, 0.43])
print("road colour", road_rgb.round(3), "from", int(near.sum()), flush=True)
z0 = a.z_lift
WHITE, YELLOW, GREEN = (0.94, 0.94, 0.92), (0.95, 0.78, 0.12), (0.20, 0.58, 0.34)
xl, xr = a.x_left, a.x_right

# crossing: base, zebra bars, stop line
flat_rect(xl, xr, -2.3, 2.3, z0 * 0.5, road_rgb * 0.85)
for xb in np.arange(xl + 0.25, xr - 0.4, 1.0):
    flat_rect(xb, xb + 0.5, -2.0, 2.0, z0, WHITE, sp=0.05)
flat_rect(xl, xr, -5.3, -5.0, z0, WHITE, sp=0.05)
# refuge island in the median
box(-10.8, -8.8, -4.0, 4.0, 0.0, 0.18, (0.78, 0.76, 0.71), side_rgb=YELLOW)
for yb in (-3.6, 3.6):
    pole(-9.8, yb, 0.18, 1.0, YELLOW, rad=0.09, bands=[(0.75, 0.85, (0.1, 0.1, 0.1))])
# signals: pole + mast arm + HAWK head facing traffic
for (px, py, arm) in ((7.4, -2.6, -2.2), (-9.8, 2.8, 2.0)):
    pole(px, py, 0.0, 4.6, (0.25, 0.27, 0.29))
    xs = np.arange(min(px, px + arm), max(px, px + arm), 0.05)
    add(local(xs, np.full(len(xs), py), np.full(len(xs), 4.5)), (0.25, 0.27, 0.29), (0.05, 0.05, 0.05))
    hx = px + arm
    box(hx - 0.22, hx + 0.22, py - 0.15, py + 0.15, 3.35, 4.45, (0.08, 0.08, 0.09), sp=0.04)
    disc_facing_back(hx - 0.1, py - 0.17, 4.2, 0.11, (1.0, 0.12, 0.08))
    disc_facing_back(hx + 0.1, py - 0.17, 4.2, 0.11, (1.0, 0.12, 0.08))
    disc_facing_back(hx, py - 0.17, 3.7, 0.11, (1.0, 0.72, 0.1))
# scooter lane along the right curb, following the road
step_m = float(np.median(np.linalg.norm(np.diff(cam, axis=0), axis=1)))
u0, u1 = uc - 40 / step_m, uc + 25 / step_m
lane_pts, edge_pts, posts = [], [], []
last_post = -1e9
s_run = 0.0
prev = None
for u in np.arange(u0, u1, 0.06 / step_m):
    o, f, r = frame_at(u)
    yloc = (o - O) @ F
    if prev is not None:
        s_run += np.linalg.norm(o - prev)
    prev = o
    if abs(yloc) < 2.4:            # the zebra carries on through the crossing
        continue
    for xx in np.arange(4.55, 6.5, 0.06):
        lane_pts.append(o + xx * r + z0 * up)
    for xx in (4.38, 4.44):
        edge_pts.append(o + xx * r + z0 * 1.1 * up)
    if s_run - last_post >= 2.5:
        posts.append((o, f, r)); last_post = s_run
add(np.array(lane_pts), GREEN, (0.045, 0.045, 0.008))
add(np.array(edge_pts), WHITE, (0.045, 0.045, 0.008))
for (o, f, r) in posts:
    zs = np.arange(0.0, 0.85, 0.035)
    ang = np.linspace(0, 2 * np.pi, 8, endpoint=False)
    gz, ga = np.meshgrid(zs, ang)
    pts = o + (4.41 + 0.04 * np.cos(ga).ravel())[:, None] * r + (0.04 * np.sin(ga).ravel())[:, None] * f + \
        gz.ravel()[:, None] * up
    cols = np.where(((gz.ravel() > 0.55) & (gz.ravel() < 0.7))[:, None], np.array([0.95, 0.45, 0.1]),
                    np.array([0.95, 0.95, 0.95])).astype(np.float32)
    parts.append((pts, cols, np.full((len(pts), 3), 0.028, np.float32), np.tile(Q_FLAT, (len(pts), 1)),
                  np.full(len(pts), 0.99, np.float32)))

new_means = np.concatenate([p[0] for p in parts]).astype(np.float32)
new_rgb = np.concatenate([p[1] for p in parts]).astype(np.float32)
new_sc = np.concatenate([p[2] for p in parts]).astype(np.float32)
new_q = np.concatenate([p[3] for p in parts]).astype(np.float32)
new_op = np.concatenate([p[4] for p in parts]).astype(np.float32)
print("concept Gaussians", len(new_means), "posts", len(posts), flush=True)

# existing Gaussians inside the new solid things (island, poles) go; paint sits on the road
inside = (lx > -10.9) & (lx < -8.7) & (np.abs(ly) < 4.1) & (lz > -0.1) & (lz < 0.25)
keep = ~inside
print("removed", int(inside.sum()), "Gaussians inside the island", flush=True)


def tensors(after):
    means = G["means"][keep] if after else G["means"]
    sh = np.concatenate([G["sh0"][:, None, :], G["shN"]], 1)
    sh = sh[keep] if after else sh
    quats = G["quats"][keep] if after else G["quats"]
    scales = np.exp(G["scales"][keep] if after else G["scales"])
    opac = 1 / (1 + np.exp(-(G["opacity"][keep] if after else G["opacity"])))
    if after:
        nsh = np.zeros((len(new_means), 16, 3), np.float32); nsh[:, 0, :] = (new_rgb - 0.5) / C0
        means = np.concatenate([means, new_means]); sh = np.concatenate([sh, nsh]); quats = np.concatenate([quats, new_q])
        scales = np.concatenate([scales, new_sc]); opac = np.concatenate([opac, new_op])
    t = lambda x: torch.tensor(np.ascontiguousarray(x), dtype=torch.float32, device=dev)
    q = t(quats); q = q / q.norm(dim=-1, keepdim=True)
    return t(means), q, t(scales), t(opac), t(sh)


from gsplat import rasterization  # noqa: E402

W = a.width
h_, w_ = P["depth"].shape[1:]
Hh = int(round(h_ * W / w_ / 2)) * 2
Kall = P["ixts"].astype(np.float32).copy()
Kall[:, 0, :] *= W / w_; Kall[:, 1, :] *= Hh / h_
rots = Rot.from_matrix(c2w[:, :3, :3]); slerp = Slerp(np.arange(N), rots)


def pose_at(u, lift=0.0, side=0.0, pitch_deg=0.0, yaw_deg=0.0):
    u = float(np.clip(u, 0, N - 1)); i0 = int(math.floor(u)); i1 = min(i0 + 1, N - 1); f = u - i0
    Rm = slerp([u]).as_matrix()[0]
    tt = c2w[i0, :3, 3] * (1 - f) + c2w[i1, :3, 3] * f + up * lift + Rm[:, 0] * side
    if yaw_deg:
        Rm = Rot.from_rotvec(up * np.radians(yaw_deg)).as_matrix() @ Rm
    if pitch_deg:
        Rm = Rm @ Rot.from_euler("x", -pitch_deg, degrees=True).as_matrix()
    M = np.eye(4); M[:3, :3] = Rm; M[:3, 3] = tt
    return np.linalg.inv(M).astype(np.float32)


ys_, xs_ = np.mgrid[0:Hh, 0:W] + 0.5


def sky(vm, K):
    d = np.stack([(xs_ - K[0, 2]) / K[0, 0], (ys_ - K[1, 2]) / K[1, 1], np.ones_like(xs_)], -1)
    Rw = np.linalg.inv(vm)[:3, :3]
    dw = d @ Rw.T
    e = np.clip((dw @ up) / np.linalg.norm(dw, axis=-1), 0, 0.6)[..., None]
    return np.array([0.80, 0.85, 0.90]) * (1 - e / 0.6) + np.array([0.52, 0.68, 0.88]) * (e / 0.6)


SC = {False: tensors(False), True: tensors(True)}


def draw(after, vm, K):
    means, q, s, o, sh = SC[after]
    out, alpha, _ = rasterization(means, q, s, o, sh, torch.tensor(vm, device=dev)[None], torch.tensor(K, device=dev)[None],
                                  W, Hh, sh_degree=3, packed=False)
    img = out[0].clamp(0, 1).cpu().numpy(); al = alpha[0].cpu().numpy()
    return (np.clip(img + (1 - al) * sky(vm, K), 0, 1) * 255).astype(np.uint8)


try:
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 15)
    FONT_S = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
except OSError:
    FONT = FONT_S = ImageFont.load_default()


def label(im, title, sub, colour):
    im = Image.fromarray(im); d = ImageDraw.Draw(im)
    tw = d.textlength(title, font=FONT); sw = d.textlength(sub, font=FONT_S)
    d.rectangle([10, 10, 22 + max(tw, sw), 52], fill=(0, 0, 0))
    d.rectangle([10, 10, 14, 52], fill=colour)
    d.text((20, 13), title, fill=(255, 255, 255), font=FONT); d.text((20, 33), sub, fill=(220, 220, 220), font=FONT_S)
    return np.asarray(im)


TODAY = ("Today", "South 90th at Narges station (3D reconstruction from public dashcam footage)")
PROP = ("Proposed Civil Concept · 3D mock-up", "Refuge crossing + protected scooter lane, placed in the AI-reconstructed street")
def _ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


PATHS = {
    "drive": lambda u: pose_at(u),
    "raised": lambda u: pose_at(u, 1.5, 0.0, 6.0),
    "high": lambda u: pose_at(u, 4.0, 0.0, 16.0),
    "crane": lambda u: pose_at(u, 9.0, -1.5, 30.0),
    # dashcam pose at u 40, easing up to the raised view by u 48 (a match dissolve from the real footage)
    "rise": lambda u: pose_at(u, 1.5 * _ease((u - 40) / 8), 0.0, 6.0 * _ease((u - 40) / 8)),
}
if a.ar:
    # ---- AR composite: real frame + concept objects rendered from the frame's own pose, occluded by the splat's depth
    import glob
    import imageio.v2 as iio
    pp = sorted(glob.glob(f"{a.pp_dir}/*.png")); raw = sorted(glob.glob(f"{a.raw_dir}/*.png"))
    FW, FH = Image.open(pp[0]).size
    # how DA3 cut its 504 x 280 input from the frame: try resize heights, centre crop; pick the best match
    di = P["image"][0].astype(np.float32)
    best = None
    for Hr in range(h_, h_ + 12):
        im = np.asarray(Image.open(pp[0]).convert("RGB").resize((w_, Hr), Image.BICUBIC)).astype(np.float32)
        for oy in range(0, Hr - h_ + 1):
            e = float(np.mean((im[oy:oy + h_] - di) ** 2))
            if best is None or e < best[0]:
                best = (e, Hr, oy)
    e, Hr, oy = best
    s = FW / w_
    print(f"DA3 crop: resize to {w_}x{Hr}, rows {oy}..{oy + h_} (mse {e:.1f}); frame {FW}x{FH}", flush=True)
    Kf = P["ixts"].astype(np.float32).copy()
    Kf[:, 0, :] *= s
    Kf[:, 1, 2] = (P["ixts"][:, 1, 2] + oy) * (FH / Hr)
    Kf[:, 1, 1] = P["ixts"][:, 1, 1] * (FH / Hr)

    def tens(arrs):
        t = lambda x: torch.tensor(np.ascontiguousarray(x), dtype=torch.float32, device=dev)
        return [t(x) for x in arrs]

    nsh = np.zeros((len(new_means), 16, 3), np.float32); nsh[:, 0, :] = (new_rgb - 0.5) / C0
    qn = new_q / np.linalg.norm(new_q, axis=1, keepdims=True)
    flat = new_sc[:, 2] < 0.01                       # road paint (and the island top): flat Gaussians
    PAINT = tens([new_means[flat], qn[flat], new_sc[flat], new_op[flat], nsh[flat]])
    SOLID = tens([new_means[~flat], qn[~flat], new_sc[~flat], new_op[~flat], nsh[~flat]])
    SCN = SC[False]

    def render_ed(sc, vm, K):
        out, alpha, _ = rasterization(*sc, torch.tensor(vm, device=dev)[None], torch.tensor(K, device=dev)[None],
                                      FW, FH, sh_degree=3, packed=False, render_mode="RGB+ED")
        return out[0, ..., :3].clamp(0, 1).cpu().numpy(), out[0, ..., 3].cpu().numpy(), alpha[0, ..., 0].cpu().numpy()

    ks = [k for k in range(len(pp)) if a.u_from <= k / 2 <= a.u_to]
    wr = iio.get_writer(f"{OUT}/concept_ar.mp4", fps=10, quality=9, macro_block_size=4)
    TODAY_AR = ("Today", "South 90th near Narges station - public dashcam footage")
    PROP_AR = ("Proposed Civil Concept · 3D mock-up",
               "Moving traffic removed by AI inpainting; crossing, refuge, signals, scooter lane added in 3D")
    with torch.no_grad():
        for n_, k in enumerate(ks):
            u = k / 2
            j = int(round(u)); vm = pose_at(u); K = Kf[j]
            bg = np.asarray(Image.open(pp[k]).convert("RGB")).astype(np.float32) / 255
            _, sd, sa = render_ed(SCN, vm, K)
            sd = np.where(sa > 0.5, sd, 1e4)
            comp = bg
            # paint lies on the road: a few cm of error in the splat's road moves its depth by metres at eye level,
            # so paint is hidden only by something clearly in front of it (a parked car); solids keep a depth test
            for obj, test in ((PAINT, lambda od: sd > 0.75 * od), (SOLID, lambda od: od < sd + np.maximum(0.6, 0.06 * od))):
                orgb, od, oa = render_ed(obj, vm, K)
                a_ = np.clip(oa, 0, 1) * test(od)
                comp = comp * (1 - a_[..., None]) + orgb * a_[..., None]
            left = np.asarray(Image.open(raw[k]).convert("RGB"))
            right = (comp * 255).astype(np.uint8)
            fr = np.concatenate([label(left, *TODAY_AR, (120, 120, 120)), label(right, *PROP_AR, (15, 124, 140))], 1)
            wr.append_data(fr)
            if n_ % 10 == 0:
                Image.fromarray(fr).save(f"{OUT}/stills/ar_{u:05.1f}.png")
    wr.close()
    print("AR video", len(ks), "frames", flush=True)
    json.dump(dict(crop=dict(resize_h=Hr, offset=oy, mse=e), frames=len(ks), u_cross=uc), open(f"{OUT}/concept_ar.json", "w"))
    print("DONE concept3d AR", flush=True)
    sys.exit(0)

if a.cams_out:
    # ---- cameras of every --frames path (same u grid) + the 'after' splat, for gs_refine.py; no rendering
    us = np.arange(a.u_from, a.u_to, a.u_step)
    cams = {}
    for name, fn in PATHS.items():
        cams[f"{name}_view"] = np.stack([fn(u) for u in us]).astype(np.float32)
        cams[f"{name}_K"] = np.stack([Kall[int(round(u))] for u in us]).astype(np.float32)
    np.savez(a.cams_out, us=us, W=W, H=Hh, up=up, **cams)
    nsh0 = (new_rgb - 0.5) / C0
    A = dict(means=np.concatenate([G["means"][keep], new_means]), sh0=np.concatenate([G["sh0"][keep], nsh0]),
             shN=np.concatenate([G["shN"][keep], np.zeros((len(new_means), 15, 3), np.float32)]),
             opacity=np.concatenate([G["opacity"][keep], np.log(new_op / (1 - new_op))]),
             scales=np.concatenate([G["scales"][keep], np.log(new_sc)]), quats=np.concatenate([G["quats"][keep], new_q]))
    save_ply(f"{OUT}/splat_concept.ply", {k: v.astype(np.float32) for k, v in A.items()})
    print("DONE concept3d cams", flush=True)
    sys.exit(0)

if a.frames:
    # ---- unlabelled frames for the Difix photoreal pass: <path>_before / _after, plus _ref = today's render from the
    # dashcam's own pose at the same u (the view the splat was trained on, so it looks like the real street)
    us = np.arange(a.u_from, a.u_to, a.u_step)
    with torch.no_grad():
        for name in a.frames.split(","):
            fn = PATHS[name]
            for sub in ("before", "after", "ref"):
                os.makedirs(f"{OUT}/frames/{name}_{sub}", exist_ok=True)
            for k, u in enumerate(us):
                K = Kall[int(round(u))]
                vm = fn(u)
                Image.fromarray(draw(False, vm, K)).save(f"{OUT}/frames/{name}_before/{k:05d}.png")
                Image.fromarray(draw(True, vm, K)).save(f"{OUT}/frames/{name}_after/{k:05d}.png")
                Image.fromarray(draw(False, PATHS["drive"](u), K)).save(f"{OUT}/frames/{name}_ref/{k:05d}.png")
            print("frames", name, len(us), flush=True)
    print("DONE concept3d frames", flush=True)
    sys.exit(0)

still_us = [uc - 14, uc - 8, uc - 4]
meta = dict(u_cross=uc, cam_h_used=H, cam_h_local=H_meas, cam_h_global=RF["cam_h"], road_rgb=road_rgb.tolist(),
            x_left=xl, x_right=xr, n_new=int(len(new_means)), n_removed=int(inside.sum()), step_m=step_m,
            stills={}, videos={})
with torch.no_grad():
    for name, fn in PATHS.items():
        for u in still_us:
            K = Kall[int(round(u))]
            vm = fn(u)
            for after in (False, True):
                im = draw(after, vm, K)
                fn_ = f"{OUT}/stills/{name}_{u:05.1f}_{'after' if after else 'before'}.png"
                Image.fromarray(label(im, *(PROP if after else TODAY), (15, 124, 140) if after else (120, 120, 120))).save(fn_)
            meta["stills"].setdefault(name, []).append(u)
        print("stills", name, flush=True)
    if not a.stills_only:
        import imageio.v2 as iio
        us = np.arange(a.u_from, a.u_to, 0.2)
        for name, fn in PATHS.items():
            wr = iio.get_writer(f"{OUT}/concept_{name}.mp4", fps=25, quality=8, macro_block_size=4)
            for u in us:
                K = Kall[int(round(u))]
                vm = fn(u)
                b = label(draw(False, vm, K), *TODAY, (120, 120, 120))
                c = label(draw(True, vm, K), *PROP, (15, 124, 140))
                wr.append_data(np.concatenate([b, c], 1))
            wr.close()
            meta["videos"][name] = len(us)
            print("video", name, len(us), flush=True)
        # the 'after' splat, for a web viewer
        A = dict(G)
        nsh0 = (new_rgb - 0.5) / C0
        A = dict(means=np.concatenate([G["means"][keep], new_means]), sh0=np.concatenate([G["sh0"][keep], nsh0]),
                 shN=np.concatenate([G["shN"][keep], np.zeros((len(new_means), 15, 3), np.float32)]),
                 opacity=np.concatenate([G["opacity"][keep], np.log(new_op / (1 - new_op))]),
                 scales=np.concatenate([G["scales"][keep], np.log(new_sc)]), quats=np.concatenate([G["quats"][keep], new_q]))
        save_ply(f"{OUT}/splat_concept.ply", {k: v.astype(np.float32) for k, v in A.items()})
json.dump(meta, open(f"{OUT}/concept3d.json", "w"), indent=1)
print("DONE concept3d", flush=True)
