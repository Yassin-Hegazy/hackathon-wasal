"""Build the georeferenced 3D scene of South 90th for the web (web/scene.html). Local, numpy/scipy/pyproj, no GPU.

    python colab/street_depth/street_scene.py --out web/media/scene [--scale 1.25]

What it does:
  1. Places the v5 splat on the map: fits rotation + offset (scale fixed, see --scale) so the camera path follows the
     eastbound carriageway of South 90th (OSM, including its bend west of the station) and the viaduct Gaussians lie on
     the OSM monorail lines. Scale: the fit prefers 1.2-1.35 (cost is flat there); 1.25 puts the reconstructed
     carriageway at ~20 m, next to the satellite reading (18.6-19.7 m).
  2. Keeps only the Gaussians the drive saw well (opaque, not needle-thin, near the path, not the road surface) and
     writes them in world metres (EPSG:32636 minus the station point), with the concept objects as a second file.
  3. Road texture from the real frames: every frame is projected onto the fitted road plane and the per-pixel median
     over all frames is taken (moving cars drop out), then blended over a zoom-19 Esri satellite mosaic.
  4. Context: GBA building footprints (heights), the OSM monorail lines and the station footprint.
Inputs: the v5 splat + DA3 poses (colab/out4d), clip F frames (data/raw/street3d/frames, extracted with ffmpeg at the
DA3 view times), data/processed/buildings_3d.gpkg, data/raw/narges.osm, data/raw/sat/{corridor_z19,area_1600m}.*
"""
import argparse, json, math, os, shutil, sys, tempfile, types, xml.etree.ElementTree as ET

import numpy as np
from PIL import Image
from pyproj import Transformer
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as Rot
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

ap = argparse.ArgumentParser()
ap.add_argument("--out", default="web/media/scene")
ap.add_argument("--scale", type=float, default=1.25)
ap.add_argument("--splat", default="colab/out4d/v4/gs5ply/F_v5/gs4/splat.ply")
ap.add_argument("--npz", default="colab/out4d/v4/gs5/F_v5/da3_pred.npz")
ap.add_argument("--frames", default="data/raw/street3d/frames")
ap.add_argument("--px", type=float, default=0.08, help="ground texture metres per pixel")
ap.add_argument("--no-fuse", action="store_true", help="plain satellite near ground (the viewer draws the road itself)")
args = ap.parse_args()
OUT = args.out
os.makedirs(OUT, exist_ok=True)
HERE = os.path.dirname(os.path.abspath(__file__))
TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:32636", always_xy=True)
TO_WGS = Transformer.from_crs("EPSG:32636", "EPSG:4326", always_xy=True)
E0, N0 = TO_UTM.transform(31.459884, 30.025453)          # world origin: the station point

# ---------------------------------------------------------------- splat + road frame (concept3d.py's geometry)
tmp = tempfile.mkdtemp()
shutil.copy(args.splat, f"{tmp}/splat.ply"); shutil.copy(args.npz, f"{tmp}/da3_pred.npz")
_t = types.ModuleType("torch"); _t.Tensor = type("Tensor", (), {}); sys.modules.setdefault("torch", _t)
src = open(f"{HERE}/concept3d.py", encoding="utf-8").read()
src = src[:src.index("from gsplat import rasterization")]
argv0 = sys.argv; sys.argv = ["concept3d.py", "--root", tmp, "--u-cross", "74"]
ns = {"__file__": f"{HERE}/concept3d.py", "__name__": "concept3d_geo"}
exec(compile(src, "concept3d.py", "exec"), ns)
sys.argv = argv0
G, keep, O, Fw, Rr, up, c2w = (ns[k] for k in ("G", "keep", "O", "F", "Rr", "up", "c2w"))
A = np.stack([Rr, Fw, up])
road = lambda p: (np.asarray(p, np.float64) - O) @ A.T
X = road(G["means"]); P = road(c2w[:, :3, 3])
op = 1 / (1 + np.exp(-G["opacity"])); sc = np.exp(G["scales"])

# ---------------------------------------------------------------- 1. fit to the map
root = ET.parse("data/raw/narges.osm").getroot()
nodes = {n.get("id"): TO_UTM.transform(float(n.get("lon")), float(n.get("lat"))) for n in root.iter("node")}
ways = []
for w in root.iter("way"):
    t = {x.get("k"): x.get("v") for x in w.findall("tag")}
    pts = [nodes[n.get("ref")] for n in w.findall("nd") if n.get("ref") in nodes]
    if pts and min(math.hypot(x - E0, y - N0) for x, y in pts) < 900:
        ways.append((t, pts))
ST = Point(E0, N0)
EB = unary_union([LineString(p) for t, p in ways if t.get("highway") == "primary" and p[-1][0] > p[0][0]
                  and LineString(p).distance(ST) < 100])
MONO = [p for t, p in ways if t.get("railway") == "monorail"]
MO = unary_union([LineString(p) for p in MONO])
STATION = [p for t, p in ways if t.get("railway") == "station" and t.get("building")]
V = X[(op > 0.5) & (X[:, 2] > 7) & (X[:, 2] < 13) & (X[:, 0] < -4) & (X[:, 0] > -22)][::5]
s = args.scale


def to_en(p, th, tx, ty):
    c, sn = math.cos(th), math.sin(th)
    return np.stack([s * (c * p[:, 1] + sn * p[:, 0]) + tx, s * (sn * p[:, 1] - c * p[:, 0]) + ty], 1)


dist = lambda pts, g: np.array([g.distance(Point(q)) for q in pts])
Ps = P[::2, :2]


def res(v):
    r1 = np.minimum(dist(to_en(Ps, *v), EB), 15)
    r2 = np.minimum(dist(to_en(V, *v), MO), 15)
    return np.concatenate([r1, 0.5 * r2 * math.sqrt(len(Ps) / len(V))])


best = None
for ex in np.arange(351350, 351620, 15):
    r = least_squares(res, [0.0, ex - P[-1, 1] * s, 3322592 + P[-1, 0] * s], loss="soft_l1", x_scale=[0.01, 5, 5])
    c = float(np.mean(np.abs(r.fun)))
    if best is None or c < best[0]:
        best = (c, r.x)
cost, (th, tx, ty) = best
pe = to_en(Ps, th, tx, ty)
fit = dict(scale=s, theta_deg=math.degrees(th), cost=cost, path_to_carriageway_p90_m=float(np.percentile(dist(pe, EB), 90)),
           viaduct_to_monorail_median_m=float(np.median(dist(to_en(V, th, tx, ty), MO))))
print("fit", fit, flush=True)
c_, s_ = math.cos(th), math.sin(th)
M = s * np.array([[s_, c_, 0], [-c_, s_, 0], [0, 0, 1]])        # road frame -> (E, N, Z) about the origin
T = np.array([tx - E0, ty - N0, 0.0])
world = lambda p_road: p_road @ M.T + T                       # metres east / north of the station point, up
Mr = M / s                                                    # rotation part

# ---------------------------------------------------------------- 2. the splat, cleaned
Pw = world(P)
d_path, _ = cKDTree(P[:, :2]).query(X[:, :2])
aniso = sc.max(1) / np.maximum(sc.min(1), 1e-6)
mid = np.sort(sc, 1)[:, 1]
good = (op > 0.35) & (sc.max(1) < 1.2) & ((aniso < 10) | (sc.max(1) < 0.12)) & (mid / sc.max(1) > 0.12) \
    & (d_path < 26) & (X[:, 2] > -1.0) & (X[:, 2] < 22)
road_surface = (X[:, 2] < 0.3) & (d_path < 16)               # replaced by the frame-fused road texture
sel = good & ~road_surface
print(f"splat: {len(X):,} -> {int(sel.sum()):,} kept ({int((good & road_surface).sum()):,} road-surface dropped)", flush=True)
q = G["quats"] / np.linalg.norm(G["quats"], axis=1, keepdims=True)
Rw = Rot.from_matrix(Mr @ A)                                  # DA3 world -> world
qw = (Rw * Rot.from_quat(q[:, [1, 2, 3, 0]])).as_quat()[:, [3, 0, 1, 2]]
rgb = np.clip(G["sh0"] * ns["C0"] + 0.5, 0, 1)


def pack(pos, scale, rgb, alpha, quat):
    order = np.argsort(-(alpha * scale.prod(1) ** (1 / 3)))
    buf = np.zeros(len(pos), dtype=[("p", "<f4", 3), ("s", "<f4", 3), ("c", "u1", 4), ("r", "u1", 4)])
    buf["p"] = pos[order]; buf["s"] = scale[order]
    buf["c"][:, :3] = np.clip(rgb[order] * 255, 0, 255); buf["c"][:, 3] = np.clip(alpha[order] * 255, 0, 255)
    qq = quat[order] / np.linalg.norm(quat[order], axis=1, keepdims=True); qq *= np.sign(qq[:, :1] + 1e-9)
    buf["r"] = np.clip(qq * 128 + 128, 0, 255)
    return buf.tobytes()


open(f"{OUT}/street.splat", "wb").write(pack(world(X[sel]), sc[sel] * s, rgb[sel], op[sel], qw[sel]))
nq = ns["new_q"] / np.linalg.norm(ns["new_q"], axis=1, keepdims=True)
nqw = (Rot.from_matrix(Mr) * Rot.from_matrix(A) * Rot.from_quat(nq[:, [1, 2, 3, 0]])).as_quat()[:, [3, 0, 1, 2]]
open(f"{OUT}/concept.splat", "wb").write(pack(world(road(ns["new_means"])), ns["new_sc"] * s, ns["new_rgb"], ns["new_op"], nqw))
inside = ~keep & sel                                           # the few Gaussians the refuge replaces
open(f"{OUT}/today.splat", "wb").write(pack(world(X[inside]), sc[inside] * s, rgb[inside], op[inside], qw[inside]))

# ---------------------------------------------------------------- 3. ground texture: satellite + frames fused on the road
lo, hi = Pw[:, :2].min(0) - 60, Pw[:, :2].max(0) + 60
px = args.px
gw, gh = int((hi[0] - lo[0]) / px), int((hi[1] - lo[1]) / px)
ex_ = lo[0] + (np.arange(gw) + 0.5) * px; ny_ = hi[1] - (np.arange(gh) + 0.5) * px      # row 0 = north
print(f"ground texture {gw} x {gh} px at {px} m", flush=True)


def sat_layer(name):
    meta = json.load(open(f"data/raw/sat/{name}.json")); im = np.asarray(Image.open(f"data/raw/sat/{name}.jpg").convert("RGB"), np.float32)
    b = meta["bounds"]; z = meta["zoom"]; n = 2 ** z
    mx = lambda lon: (lon + 180) / 360 * n * 256
    my = lambda lat: (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n * 256
    x0, y0 = mx(b["west"]), my(b["north"])
    return im, mx, my, x0, y0


def sample_sat(name, E, N):
    im, mx, my, x0, y0 = sat_layer(name)
    lon, lat = TO_WGS.transform(E + E0, N + N0)
    cx, cy = mx(lon) - x0, my(lat) - y0
    return np.stack([map_coordinates(im[..., k], [cy, cx], order=1, mode="nearest") for k in range(3)], -1)


GE, GN = np.meshgrid(ex_, ny_)
ground = sample_sat("corridor_z19", GE.ravel(), GN.ravel()).reshape(gh, gw, 3)

# frames -> road plane (road frame z = 0), per-pixel median over the frames that see it
Pda = np.load(args.npz)
Kd = Pda["ixts"].astype(np.float64)
frames = sorted(f for f in os.listdir(args.frames) if f.endswith(".jpg"))
W_, H_ = Image.open(f"{args.frames}/{frames[0]}").size
sx, sy = W_ / Pda["image"].shape[2], H_ / Pda["image"].shape[1]
Minv = np.linalg.inv(M)
gwrld = np.stack([GE.ravel(), GN.ravel(), np.zeros(GE.size)], 1)
groad = (gwrld - T) @ Minv.T                                   # road frame
gda3 = groad @ A + O                                           # DA3 world (A orthonormal: inverse = transpose)
near_path, _ = cKDTree(P[:, :2]).query(groad[:, :2])
todo = np.flatnonzero(near_path < 19)
if args.no_fuse:
    todo = todo[:0]
print(f"fusing {len(todo):,} road pixels from {len(frames)} frames", flush=True)
mask_img = np.ones((H_, W_), bool)
mask_img[int(H_ * 0.86):, :] = False                           # dashboard / hood
mask_img[int(H_ * 0.80):, int(W_ * 0.80):] = False             # channel logo
_, near_view = cKDTree(P[:, :2]).query(groad[todo, :2])
cache = {}


def frame(k):
    if k not in cache:
        if len(cache) > 40:
            cache.pop(next(iter(cache)))
        cache[k] = np.asarray(Image.open(f"{args.frames}/{frames[k]}").convert("RGB"), np.float32)
    return cache[k]


med = np.zeros((len(todo), 3), np.float32); nobs = np.zeros(len(todo), int)
NV = len(frames)
for i0 in range(0, NV, 6):                                     # chunks of 6 views (~15 m of road)
    ch = np.flatnonzero((near_view >= i0) & (near_view < i0 + 6))
    if not len(ch):
        continue
    ks = range(max(0, i0 - 16), min(NV, i0 + 6))               # frames that can see this stretch ahead of them
    cols = np.full((len(ks), len(ch), 3), np.nan, np.float32)
    for a_, k in enumerate(ks):
        w2c = np.linalg.inv(c2w[k])
        pc = gda3[todo[ch]] @ w2c[:3, :3].T + w2c[:3, 3]
        z = pc[:, 2]
        ok = (z > 2.5) & (z < 30)
        K = Kd[k].copy(); K[0] *= sx; K[1] *= sy
        u = K[0, 0] * pc[:, 0] / np.maximum(z, 1e-3) + K[0, 2]; v = K[1, 1] * pc[:, 1] / np.maximum(z, 1e-3) + K[1, 2]
        ok &= (u >= 1) & (u < W_ - 2) & (v >= 1) & (v < H_ - 2)
        ok[ok] &= mask_img[v[ok].astype(int), u[ok].astype(int)]
        j = np.flatnonzero(ok)
        if len(j):
            im = frame(k)
            cols[a_, j] = np.stack([map_coordinates(im[..., c], [v[j], u[j]], order=1) for c in range(3)], -1)
    nobs[ch] = np.isfinite(cols[..., 0]).sum(0)
    with np.errstate(all="ignore"):
        med[ch] = np.nan_to_num(np.nanmedian(cols, 0))         # moving cars drop out
    print(f"  views {i0}-{i0 + 5}: {len(ch):,} px", flush=True)
cov = nobs >= 3
alpha_flat = np.zeros(GE.size, np.float32); alpha_flat[todo[cov]] = 1
alpha = alpha_flat.reshape(gh, gw)
alpha = np.clip(gaussian_filter(alpha * (distance_transform_edt(alpha) > 6), 10), 0, 1)   # feathered edge
fused = ground.reshape(-1, 3).copy(); fused[todo[cov]] = med[cov]
fused = fused.reshape(gh, gw, 3)
# match the satellite's tone to the frames' so the seam is soft
m_ = alpha > 0.9
if m_.any():
    gain = (fused[m_].mean(0) + 1) / (ground[m_].mean(0) + 1)
    ground = np.clip(ground * gain, 0, 255)
out_img = ground * (1 - alpha[..., None]) + fused * alpha[..., None]
Image.fromarray(np.clip(out_img, 0, 255).astype(np.uint8)).save(f"{OUT}/ground_near.jpg", quality=88)


# wide ground: the 3.2 km zoom-16 mosaic, as is (its bounds in world metres)
far = json.load(open("data/raw/sat/area_1600m.json"))
b = far["bounds"]
fw = [TO_UTM.transform(b["west"], b["south"]), TO_UTM.transform(b["east"], b["north"])]
shutil.copy("data/raw/sat/area_1600m.jpg", f"{OUT}/ground_far.jpg")

# ---------------------------------------------------------------- 4. context: buildings, monorail, station
import geopandas as gpd  # noqa: E402
B = gpd.read_file("data/processed/buildings_3d.gpkg")
blds = []
for g, h in zip(B.geometry, B["height_m"]):
    for poly in getattr(g, "geoms", [g]):
        ring = np.asarray(poly.exterior.coords)[:-1] - [E0, N0]
        blds.append([round(float(h), 1), np.round(ring, 1).ravel().tolist()])
meta = dict(
    origin_utm36n=[E0, N0], fit=fit,
    note="world = metres east, north of the Narges station point (EPSG:32636), z up; road at z = 0",
    path=np.round(Pw, 2).tolist(),
    path_forward=np.round((P[1:] - P[:-1]) @ M.T, 3).tolist(),
    ground_near=dict(file="ground_near.jpg", west=float(lo[0]), east=float(lo[0] + gw * px), south=float(hi[1] - gh * px), north=float(hi[1])),
    ground_far=dict(file="ground_far.jpg", west=fw[0][0] - E0, south=fw[0][1] - N0, east=fw[1][0] - E0, north=fw[1][1] - N0),
    monorail=[np.round(np.asarray(p) - [E0, N0], 1).tolist() for p in MONO],
    station=[np.round(np.asarray(p) - [E0, N0], 1).tolist() for p in STATION],
    splat_extent=dict(along=[0, float(np.linalg.norm(np.diff(Pw[:, :2], axis=0), axis=1).sum())]),
    concept_labels=[dict(t=L[0], s=L[1], p=np.round(world(np.array([L[2]], float))[0], 2).tolist()) for L in (
        ("Signalised crossing (X-06 site)", "zebra + stop line, refuge in the median", [-1.0, 0.0, 0.3]),
        ("Refuge island", "cross one direction at a time", [-9.8, 0.0, 0.6]),
        ("HAWK signal", "dark until a walker presses", [5.2, -2.6, 4.9]),
        ("Protected scooter lane", "2 m, delineator posts every 2.5 m", [5.5, -22.0, 0.4]))],
    counts=dict(street=int(sel.sum()), concept=int(len(ns["new_means"])), buildings=len(blds)),
    sources=dict(splat="v5 splat from clip F (YouTube: خروجة 5roga), DA3 poses + own gsplat trainer",
                 ground="Esri World Imagery (Esri, Maxar, Earthstar Geographics) + road texture fused from clip F",
                 buildings="GlobalBuildingAtlas heights", lines="OpenStreetMap"),
)
json.dump(meta, open(f"{OUT}/scene.json", "w"))
json.dump(blds, open(f"{OUT}/buildings.json", "w"), separators=(",", ":"))
for f in sorted(os.listdir(OUT)):
    print(f"{f:22s} {os.path.getsize(f'{OUT}/{f}') / 1e6:6.2f} MB")
shutil.rmtree(tmp, ignore_errors=True)
