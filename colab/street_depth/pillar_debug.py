"""Draw the pillar clusters found by pillars.py on a frame (eye check). usage: python pillar_debug.py OUTDIR CLIPSDIR CLIP T"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(__file__))
import measure as m, pillars as p
from stills import frame_at
from render import font
outdir, clipsdir, clip, t = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
od = os.path.join(outdir, clip)
meta = json.load(open(os.path.join(od, "meta.json")))
sg, dz = np.load(os.path.join(od, "seg.npz")), np.load(os.path.join(od, "depthpro2.npz"))
id2 = {int(k): v for k, v in json.loads(str(sg["id2label"])).items()}
k = int(round(t * 10)); D, L = dz["depth"][k], sg["labels"][k]
h, w = D.shape; f = float(dz["f_px"]) * w / meta["full_hw"][1]
cl, (n, d, x, z) = p.frame_pillars(D, L, id2, f)
P = m.backproject(D.astype(np.float32), f, w / 2, h / 2)
lat, fw, hgt = m.dot3(P, x), m.dot3(P, z), m.dot3(P, n) + d
br = np.isin(L, m.ids_for(id2, {"bridge"})) & (hgt > 0.3) & (hgt < 2.5) & (fw > 5) & (fw < p.FWD_MAX)
fr = frame_at(clipsdir, clip, dz["frame_idx"][k]); H, W = fr.shape[:2]; s = W / w
im = Image.fromarray(fr); dr = ImageDraw.Draw(im)
ov = np.zeros((h, w, 4), np.uint8); ov[br] = (255, 0, 255, 140)
im = Image.alpha_composite(im.convert("RGBA"), Image.fromarray(ov).resize((W, H))).convert("RGB"); dr = ImageDraw.Draw(im)
for i, c in enumerate(cl):
    sel = br & (fw >= c[3]) & (fw <= c[4])
    ys, xs = np.nonzero(sel)
    if len(xs):
        cx, cy = xs.mean() * s, ys.min() * s
        dr.text((cx - 30, cy - 50), f"{c[0]:.1f}m", fill=(255, 255, 0), font=font(30))
print(clip, t, [(round(c[0], 1), round(c[1], 1), c[2]) for c in cl], "gaps", [(round(a, 1), round(g, 1)) for a, g in p.spacings(cl)])
im.save(os.path.join(outdir, f"pillars_debug_{clip}_t{t:.1f}.png"))
