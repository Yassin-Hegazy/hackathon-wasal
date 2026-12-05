"""Annotated stills: carriageway width arrow drawn on the real frame, plus crops of flagged pedestrians.

usage: python stills.py OUTDIR CLIPS_DIR --clip F --t 13.0 --label "≈16.6 m (15–18 m) · 4 lanes"
       python stills.py OUTDIR CLIPS_DIR --clip F --peds   (one crop per flagged in-road track, for the C5 eye check)
"""
import argparse, json, os, sys
import numpy as np
import cv2
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
import measure as m
from render import CLIPS, font


def frame_at(clipsdir, clip, fidx):
    cap = cv2.VideoCapture(os.path.join(clipsdir, CLIPS[clip][0]))
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(fidx))
    ok, fr = cap.read()
    return fr[..., ::-1].copy()


def width_still(a):
    od = os.path.join(a.outdir, a.clip)
    dp, sg = np.load(os.path.join(od, "depthpro2.npz")), np.load(os.path.join(od, "seg.npz"))
    meta = json.load(open(os.path.join(od, "meta.json")))
    id2 = {int(k): v for k, v in json.loads(str(sg["id2label"])).items()}
    k = int(round(a.t * 10))
    D, L = dp["depth"][k].astype(np.float32), sg["labels"][k]
    h, w = D.shape
    f = float(dp["f_px"]) * w / meta["full_hw"][1]
    P = m.backproject(D, f, w / 2, h / 2)
    Z = P[..., 2]
    road = np.isin(L, m.ids_for(id2, m.DRIVABLE)) & (Z > 2) & (Z < 30)
    n, d, _ = m.fit_plane(P[road][::2])
    x = np.array([1.0, 0, 0]) - n[0] * n
    x /= np.linalg.norm(x)
    z = np.cross(x, n)
    z = z if z[2] > 0 else -z
    lat, fw, hgt = m.dot3(P, x), m.dot3(P, z), m.dot3(P, n) + d
    ok = (Z > 2) & (Z < 60) & (np.abs(hgt) < 3)
    sl = ok & (fw > a.fwd - 3) & (fw < a.fwd + 3)
    left, right = m.edges_in_slice(lat[sl & np.isin(L, m.ids_for(id2, m.DRIVABLE | m.VEHICLE))],
                                   lat[sl & np.isin(L, m.ids_for(id2, m.BOUNDARY)) & (hgt < 1.5)])
    # 3D points on the road plane at (lateral, forward = a.fwd), projected back into the full-res frame
    c0 = -d * n  # foot of the camera on the plane
    fr = frame_at(a.clipsdir, a.clip, dp["frame_idx"][k])
    H, W = fr.shape[:2]
    F = f * W / w

    def proj(lt):
        p = c0 + lt * x + a.fwd * z
        return (W / 2 + F * p[0] / p[2], H / 2 + F * p[1] / p[2])

    im = Image.fromarray(fr)
    dr = ImageDraw.Draw(im)
    if left is not None and right is not None:
        pl, pr = proj(left), proj(right)
        dr.line([pl, pr], fill=(255, 220, 0), width=6)
        for p in (pl, pr):
            dr.line([(p[0], p[1] - 22), (p[0], p[1] + 22)], fill=(255, 220, 0), width=6)
        txt = a.label or f"≈ {right - left:.1f} m"
        tx, ty = (pl[0] + pr[0]) / 2, min(pl[1], pr[1]) - 70
        tw = dr.textlength(txt, font=font(44))
        dr.rectangle([tx - tw / 2 - 14, ty - 8, tx + tw / 2 + 14, ty + 56], fill=(0, 0, 0))
        dr.text((tx - tw / 2, ty), txt, fill=(255, 220, 0), font=font(44))
    dr.rectangle([0, H - 44, W, H], fill=(0, 0, 0))
    dr.text((14, H - 40), CLIPS[a.clip][1] + "   ·   " + a.footer,
            fill=(255, 255, 255), font=font(28))
    out = os.path.join(a.outdir, f"{a.clip}_width_t{a.t:.1f}.png")
    im.save(out)
    print("wrote", out, "edges", left, right, "width", None if left is None or right is None else round(right - left, 2))


def ped_crops(a):
    raw = json.load(open(os.path.join(a.outdir, "street_measurements_raw.json")))[a.clip]
    det = np.load(os.path.join(a.outdir, a.clip, "det.npz"))
    meta = json.load(open(os.path.join(a.outdir, a.clip, "meta.json")))
    rows = det["rows"]
    for p in raw.get("ped_in_road", []):
        fi = p["frames"][len(p["frames"]) // 2]
        r = rows[(rows[:, 0] == fi) & (rows[:, 7] == p["tracker_id"])][0]
        fr = frame_at(a.clipsdir, a.clip, fi)
        s = fr.shape[1] / meta["full_hw"][1]
        x1, y1, x2, y2 = (r[1:5] * s).astype(int)
        im = Image.fromarray(fr)
        ImageDraw.Draw(im).rectangle([x1, y1, x2, y2], outline=(255, 40, 40), width=5)
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        crop = im.crop((max(0, cx - 480), max(0, cy - 270), cx + 480, cy + 270))
        out = os.path.join(a.outdir, f"{a.clip}_ped_track{p['tracker_id']}_f{fi}.png")
        crop.save(out)
        print("wrote", out, "t=%.1fs" % (fi / 30), "run", p["max_run"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("clipsdir")
    ap.add_argument("--clip", default="F")
    ap.add_argument("--t", type=float, default=13.0)
    ap.add_argument("--fwd", type=float, default=18.0)
    ap.add_argument("--label", default=None)
    ap.add_argument("--peds", action="store_true")
    ap.add_argument("--footer", default="Width: Google satellite (©2026 Airbus/Maxar) + 5 painted lanes · depth models: 17–24 m")
    a = ap.parse_args()
    ped_crops(a) if a.peds else width_still(a)
