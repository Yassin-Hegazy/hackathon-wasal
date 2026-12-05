"""Colab VM (main env): frames + car/person masks for ProPainter.

usage: python inpaint_prep.py --clip F --t0 2 --t1 28 --fps 10 --width 960
writes /content/inp/<clip>/frames/%05d.png (W x H, H a multiple of 8), masks/%05d.png (255 = remove), meta.json
Masks: every vehicle and person class from the Mapillary segmentation at the matching 10-fps frame, dilated 6 px.
"""
import argparse, glob, json, os, subprocess
import numpy as np
from PIL import Image
from scipy import ndimage

CLIPS = {"F": "F_arterial_eastbound_2026-09_0840-0910.mp4", "B": "B_arterial_eastbound_station_0250-0310.mp4"}
DYN = {"car", "bus", "truck", "motorcycle", "bicycle", "person", "bicyclist", "motorcyclist", "other rider", "other vehicle",
       "trailer", "caravan", "on rails", "boat", "wheeled slow", "ego vehicle"}
ap = argparse.ArgumentParser()
ap.add_argument("--clip", default="F")
ap.add_argument("--t0", type=float, default=2.0)
ap.add_argument("--t1", type=float, default=28.0)
ap.add_argument("--fps", type=float, default=10.0)
ap.add_argument("--width", type=int, default=960)
ap.add_argument("--dilate", type=int, default=6)
ap.add_argument("--shadow", type=float, default=0.3, help="extend each vehicle mask down by this fraction of its height")
ap.add_argument("--moving", default="", help="npz from moving_masks.py: remove only moving vehicles (+ people), keep parked")
a = ap.parse_args()
root = f"/content/inp/{a.clip}"
for d in ("frames", "masks", "raw"):
    os.makedirs(f"{root}/{d}", exist_ok=True)
    for f in glob.glob(f"{root}/{d}/*"):
        os.remove(f)
H = int(round(a.width * 9 / 16 / 8)) * 8          # 960 -> 536 (ProPainter wants multiples of 8)
subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(a.t0), "-t", str(a.t1 - a.t0), "-i", f"/content/clips/{CLIPS[a.clip]}",
                "-vf", f"fps={a.fps},scale={a.width}:{H}:flags=bicubic", f"{root}/raw/%05d.png"], check=True)
raw = sorted(glob.glob(f"{root}/raw/*.png"))
sg = np.load(f"/content/masks/{a.clip}/seg.npz")
id2 = {int(k): v.lower() for k, v in json.loads(str(sg["id2label"])).items()}
dyn_ids = [k for k, v in id2.items() if v in DYN]
veh_ids = [k for k, v in id2.items() if v in DYN and v not in ("person", "ego vehicle")]
seg_idx = sg["frame_idx"]
MV = np.load(a.moving) if a.moving else None
src = [int(round((a.t0 + k / a.fps) * 30)) for k in range(len(raw))]
cover = []
for k, f in enumerate(raw):
    s = int(np.argmin(np.abs(seg_idx - src[k])))
    L = np.asarray(Image.fromarray(sg["labels"][s].astype(np.uint16)).resize((a.width, H), Image.NEAREST))
    m = np.isin(L, dyn_ids)
    shadow_src = np.isin(L, veh_ids)                 # which vehicle blobs get a shadow box
    if MV is not None:
        # moving masks come from the 5-fps DA3 frames: take the two nearest
        d = np.abs(MV["src_idx"] - src[k]); near = np.argsort(d)[:2]
        mv = np.zeros(MV["moving"].shape[1:], bool)
        for j in near:
            if d[j] <= 6:
                mv |= MV["moving"][j]
        mv = np.asarray(Image.fromarray(mv).resize((a.width, H), Image.NEAREST))
        veh_all = np.isin(L, veh_ids)
        m = np.isin(L, [i for i in dyn_ids if i not in veh_ids])            # people, riders, ego: always removed
        whole = np.zeros_like(m)
        lab, _ = ndimage.label(ndimage.binary_erosion(veh_all, iterations=1))
        for c, sl in enumerate(ndimage.find_objects(lab), 1):
            blob = lab[sl] == c
            # mostly moving: the whole car goes (no half-minibus left). Decided on the undilated mask (dilating would
            # swallow small distant parked cars) with a lower bar, since the 5-fps mask lags odd 10-fps frames by 0.1 s
            if (mv[sl] & blob).sum() >= 0.35 * blob.sum():
                whole[sl] |= blob
            else:                                            # a parked row touching a passing car: only the moving
                part = ndimage.binary_opening(blob & mv[sl], iterations=2)   # pixels, no dilation into the row
                pl, pn = ndimage.label(part)
                if pn:
                    sizes = ndimage.sum(part, pl, range(1, pn + 1))
                    m[sl] |= np.isin(pl, 1 + np.nonzero(sizes >= 150)[0])
        whole = ndimage.binary_dilation(whole, iterations=1) & veh_all
        m |= whole
        shadow_src = whole                                   # parked cars and fragments get no shadow box
    # cast shadows: the segmenter labels the car body, not the dark patch on the asphalt under/behind it, which then
    # survives inpainting as a black puddle. Extend each (moving) vehicle blob straight down by a fraction of its height.
    if a.shadow > 0:
        lab, _ = ndimage.label(shadow_src)
        for sl in ndimage.find_objects(lab):
            y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
            if (y1 - y0) < 6:
                continue
            pad = int(0.08 * (x1 - x0)) + 2
            m[max(y1 - (y1 - y0) // 4, 0):min(y1 + int(a.shadow * (y1 - y0)), H), max(x0 - pad, 0):x1 + pad] = True
    m = ndimage.binary_dilation(m, iterations=a.dilate)
    cover.append(float(m.mean()))
    os.replace(f, f"{root}/frames/{k:05d}.png")
    Image.fromarray((m * 255).astype(np.uint8)).save(f"{root}/masks/{k:05d}.png")
meta = {"clip": CLIPS[a.clip], "t0": a.t0, "t1": a.t1, "fps": a.fps, "W": a.width, "H": H, "n": len(raw), "src_idx_30fps": src,
        "moving_only": bool(a.moving), "mask_cover_mean": float(np.mean(cover)), "mask_cover_max": float(np.max(cover))}
json.dump(meta, open(f"{root}/meta.json", "w"), indent=1)
print("INPAINT PREP DONE", {k: v for k, v in meta.items() if k != "src_idx_30fps"}, flush=True)
