"""Export the v5 street splat (+ concept A Gaussians) for the web viewer (web/street3d.html). numpy/scipy only.

    python web_splat.py --splat .../gs5ply/F_v5/gs4/splat.ply --npz .../gs5/F_v5/da3_pred.npz --out web/media/street3d

Reuses concept3d.py's geometry (the part before rendering) so the web objects are the ones in the videos.
Everything is written in the road frame of view u_cross: x = metres right of travel, y = metres ahead, z = up, road z=0.
Files (32 bytes per Gaussian: xyz f32, scale xyz f32 (metres), rgba u8, quat wxyz u8):
  base.splat     the street, in both views          today.splat   the few Gaussians the refuge island replaces
  concept.splat  crossing, refuge, signals, scooter lane            meta.json     camera path, labels, frame
"""
import argparse, json, os, shutil, sys, tempfile, types

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as Rot

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--splat", required=True)
ap.add_argument("--npz", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--u-cross", type=float, default=74.0)
ap.add_argument("--corridor", type=float, default=28.0, help="keep Gaussians within this many metres of the path")
ap.add_argument("--min-opacity", type=float, default=0.12)
ap.add_argument("--max-scale", type=float, default=2.0)
args = ap.parse_args()

# ---- run concept3d.py's geometry: everything before the renderer import
tmp = tempfile.mkdtemp()
shutil.copy(args.splat, f"{tmp}/splat.ply"); shutil.copy(args.npz, f"{tmp}/da3_pred.npz")
_t = types.ModuleType("torch"); _t.Tensor = type("Tensor", (), {}); sys.modules.setdefault("torch", _t)
src = open(f"{HERE}/concept3d.py", encoding="utf-8").read()
src = src[:src.index("from gsplat import rasterization")]
sys.argv = ["concept3d.py", "--root", tmp, "--u-cross", str(args.u_cross)]
ns = {"__file__": f"{HERE}/concept3d.py", "__name__": "concept3d_geo"}
exec(compile(src, "concept3d.py", "exec"), ns)
G, keep, O, Fw, Rr, up, cam, c2w = (ns[k] for k in ("G", "keep", "O", "F", "Rr", "up", "cam", "c2w"))
A = np.stack([Rr, Fw, up])                      # world -> road frame (rows)
to_loc = lambda p: (np.asarray(p, np.float64) - O) @ A.T
RA = Rot.from_matrix(A)
C0 = ns["C0"]

# ---- the street Gaussians, cropped to a corridor along the drive
X = to_loc(G["means"]); P = to_loc(cam)
op = 1 / (1 + np.exp(-G["opacity"]))
sc = np.exp(G["scales"])
dist, _ = cKDTree(P[:, :2]).query(X[:, :2])
m = (dist < args.corridor) & (X[:, 2] > -3) & (X[:, 2] < 30) & (op > args.min_opacity) & (sc.max(1) < args.max_scale)
print(f"street Gaussians {len(X):,} -> {int(m.sum()):,} in the corridor", flush=True)
q = G["quats"] / np.linalg.norm(G["quats"], axis=1, keepdims=True)
ql = (RA * Rot.from_quat(q[:, [1, 2, 3, 0]])).as_quat()[:, [3, 0, 1, 2]]
rgb = np.clip(G["sh0"] * C0 + 0.5, 0, 1)


def pack(pos, scale, rgb, alpha, quat):
    n = len(pos)
    order = np.argsort(-(alpha * scale.prod(1) ** (1 / 3)))   # big, opaque first: the page fills in progressively
    buf = np.zeros(n, dtype=[("p", "<f4", 3), ("s", "<f4", 3), ("c", "u1", 4), ("r", "u1", 4)])
    buf["p"] = pos[order]; buf["s"] = scale[order]
    buf["c"][:, :3] = np.clip(rgb[order] * 255, 0, 255); buf["c"][:, 3] = np.clip(alpha[order] * 255, 0, 255)
    qq = quat[order] / np.linalg.norm(quat[order], axis=1, keepdims=True)
    qq *= np.sign(qq[:, :1] + 1e-9)
    buf["r"] = np.clip(qq * 128 + 128, 0, 255)
    return buf.tobytes()


os.makedirs(args.out, exist_ok=True)
both, only_today = m & keep, m & ~keep
for name, sel in (("base", both), ("today", only_today)):
    open(f"{args.out}/{name}.splat", "wb").write(pack(X[sel], sc[sel], rgb[sel], op[sel], ql[sel]))
nm, nq = ns["new_means"], ns["new_q"]
nql = (RA * Rot.from_quat((nq / np.linalg.norm(nq, axis=1, keepdims=True))[:, [1, 2, 3, 0]])).as_quat()[:, [3, 0, 1, 2]]
open(f"{args.out}/concept.splat", "wb").write(pack(to_loc(nm), ns["new_sc"], ns["new_rgb"], ns["new_op"], nql))

# ---- camera path (road frame) for the "drive" slider and the presets
fwd = c2w[:, :3, 2] @ A.T; dn = c2w[:, :3, 1] @ A.T
step = float(ns["step_m"])
meta = dict(
    frame="road frame of dashcam view u_cross: x right of travel, y ahead, z up, metres; road at z=0",
    u_cross=args.u_cross, cam_h=float(ns["H"]), step_m=step,
    path=[dict(p=[round(float(v), 3) for v in P[i]], f=[round(float(v), 4) for v in fwd[i]],
               d=[round(float(v), 4) for v in dn[i]]) for i in range(len(P))],
    counts=dict(base=int(both.sum()), today=int(only_today.sum()), concept=int(len(nm))),
    labels=[
        dict(id="crossing", p=[-1.0, 0.0, 0.3], t="Signalised crossing (X-06 site)", s="zebra + stop line, 15 m kerb to refuge"),
        dict(id="refuge", p=[-9.8, 0.0, 0.6], t="Refuge island", s="cross one direction at a time"),
        dict(id="hawk", p=[5.2, -2.6, 4.9], t="HAWK signal", s="dark until a walker presses"),
        dict(id="lane", p=[5.5, -22.0, 0.4], t="Protected scooter lane", s="2 m, delineator posts every 2.5 m"),
    ],
    source="v5 splat (DA3 poses + own gsplat trainer, moving cars removed) from one dashcam drive (clip F); "
           "concept objects are procedural Gaussians (concept3d.py), a 3D mock-up",
)
json.dump(meta, open(f"{args.out}/meta.json", "w"))
for f in sorted(os.listdir(args.out)):
    print(f, os.path.getsize(f"{args.out}/{f}") // 1024, "KB")
shutil.rmtree(tmp, ignore_errors=True)
