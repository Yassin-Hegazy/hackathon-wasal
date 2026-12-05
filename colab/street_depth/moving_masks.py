"""Local (CPU): which vehicle pixels are moving traffic, from DA3 on the raw (car-in) frames.

A vehicle pixel is parked when its DA3 depth, re-projected into views i-4, i-2, i+2, i+4, lands on vehicle pixels at
the same depth (20 %). Same test as gs_train_v3 (where parked cars were kept); here it decides what ProPainter removes,
so the curb rows stay real instead of becoming an inpainted smear.

usage: python moving_masks.py DA3_RAW_PRED.npz SEG.npz OUT.npz [--sheet sheet.jpg]
OUT: moving (N,h,w) bool at DA3 resolution (vehicles judged moving + every person), src_idx (30-fps frame of each)
"""
import argparse, json
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

DYN = {"car", "bus", "truck", "motorcycle", "bicycle", "person", "bicyclist", "motorcyclist", "other rider", "other vehicle",
       "trailer", "caravan", "on rails", "boat", "wheeled slow", "ego vehicle"}
PERSON = {"person", "bicyclist", "motorcyclist", "other rider"}

ap = argparse.ArgumentParser()
ap.add_argument("pred"); ap.add_argument("seg"); ap.add_argument("out")
ap.add_argument("--tol", type=float, default=0.20)
ap.add_argument("--sheet", default="")
a = ap.parse_args()
P = np.load(a.pred)
D = P["depth"].astype(np.float32); K0 = P["ixts"].astype(np.float64); src = P["src_idx"]
N, h, w = D.shape
w2c = np.tile(np.eye(4), (N, 1, 1)); w2c[:, :3, :4] = P["exts"]; c2w = np.linalg.inv(w2c)
sg = np.load(a.seg)
id2 = {int(k): v.lower() for k, v in json.loads(str(sg["id2label"])).items()}
veh_ids = [k for k, v in id2.items() if v in DYN and v not in PERSON and v != "ego vehicle"]
ppl_ids = [k for k, v in id2.items() if v in PERSON]
seg_idx = sg["frame_idx"]
Llo = []
for i in range(N):
    k = int(np.argmin(np.abs(seg_idx - src[i])))
    Llo.append(np.asarray(Image.fromarray(sg["labels"][k].astype(np.uint16)).resize((w, h), Image.NEAREST)))
VEH = [np.isin(L, veh_ids) for L in Llo]


def moving(i):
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
        same = ok & (np.abs(D[j][vv, uu] - zj) / np.maximum(zj, 1e-3) < a.tol) & VEH[j][vv, uu]
        cons += same; val += ok
    sc = np.zeros(V.shape, np.float32); wt = np.zeros(V.shape, np.float32)
    sc[ys, xs] = cons / np.maximum(val, 1); wt[ys, xs] = val > 0
    num, den = ndimage.uniform_filter(sc * wt, 7), ndimage.uniform_filter(wt, 7)
    st = V & (np.where(den > 0, num / np.maximum(den, 1e-6), 0) > 0.5)
    st = ndimage.binary_opening(st, iterations=1)
    lab, nl = ndimage.label(st)
    keep = []
    for c in range(1, nl + 1):
        blob = lab == c
        if blob.sum() < 40:
            continue
        ring = ndimage.binary_dilation(blob, iterations=3) & ~blob
        if (ring & V & ~st).sum() > 0.6 * ring.sum():   # a 'static' patch inside a moving car (flat panel) -> moving
            continue
        keep.append(c)
    st = np.isin(lab, keep)
    mov |= V & ~st
    return mov, int(st.sum()), int(V.sum())


M = np.zeros((N, h, w), bool); park = veh = 0
for i in range(N):
    M[i], s, v = moving(i); park += s; veh += v
np.savez_compressed(a.out, moving=M, src_idx=src)
print(f"MOVING MASKS DONE n={N} parked share of vehicle px {park / max(veh, 1):.1%}", flush=True)
if a.sheet:
    rows = []
    for i in np.linspace(5, N - 6, 6).astype(int):
        im = P["image"][i].astype(np.float32)
        V = VEH[i]
        ov = im.copy()
        ov[V & ~M[i]] = 0.45 * ov[V & ~M[i]] + 0.55 * np.array([40, 200, 60])   # kept as parked: green
        ov[M[i]] = 0.45 * ov[M[i]] + 0.55 * np.array([230, 40, 40])             # removed (moving / person): red
        t = Image.fromarray(np.concatenate([im, ov], 1).astype(np.uint8))
        ImageDraw.Draw(t).text((6, 4), f"frame {i}  green = kept (parked), red = removed", fill="yellow")
        rows.append(np.asarray(t))
    Image.fromarray(np.concatenate(rows, 0)).save(a.sheet, quality=85)
