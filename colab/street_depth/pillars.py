"""Scale check: spacing of the monorail guideway pillars, measured in each clip's depth.

The pillars are a fixed, evenly spaced structure along South 90th, so their spacing is the same physical length in
clips F and B. Measured spacing / satellite spacing = that clip's depth scale error, which can then be divided out
of the carriageway width.

Pillar bases = Mask2Former 'Bridge' pixels 0.3-2.5 m above the RANSAC road plane. Per frame, those points are
split into clusters along the forward axis (gap > 2 m starts a new pillar); consecutive cluster centres give spacings.

usage: python pillars.py OUTDIR --clips F,B [--win F:0:30,B:0:20] [--debug F:3.0,B:12.0]
"""
import argparse, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import measure as m

FWD_MAX = 70.0


def frame_pillars(D, L, id2, f):
    h, w = D.shape
    P = m.backproject(D.astype(np.float32), f, w / 2, h / 2)
    Z = P[..., 2]
    road = np.isin(L, m.ids_for(id2, m.DRIVABLE)) & (Z > 2) & (Z < 30)
    pl = m.fit_plane(P[road][::2], iters=150)
    if pl is None:
        return None
    n, d, _ = pl
    x = np.array([1.0, 0, 0]) - n[0] * n
    x /= np.linalg.norm(x)
    z = np.cross(x, n)
    z = z if z[2] > 0 else -z
    br = np.isin(L, m.ids_for(id2, {"bridge"})) & (Z > 2) & (Z < 120)
    Q = P[br]
    lat, fw, hgt = m.dot3(Q, x), m.dot3(Q, z), m.dot3(Q, n) + d
    ok = (hgt > 0.3) & (hgt < 2.5) & (fw > 5) & (fw < FWD_MAX)
    lat, fw = lat[ok], fw[ok]
    if len(fw) < 30:
        return []
    o = np.argsort(fw)
    lat, fw = lat[o], fw[o]
    cuts = np.where(np.diff(fw) > 2.0)[0] + 1
    out = []
    for a, b in zip(np.r_[0, cuts], np.r_[cuts, len(fw)]):
        if b - a >= 20:
            out.append((float(np.median(fw[a:b])), float(np.median(lat[a:b])), int(b - a), float(fw[a]), float(fw[b - 1])))
    return out, (n, d, x, z)


def spacings(clusters, lat_tol=2.5, min_gap=8.0, max_gap=60.0):
    """Consecutive pillar gaps, keeping clusters on one line (same lateral offset as the nearest pillar)."""
    if len(clusters) < 2:
        return []
    lat0 = clusters[0][1]
    line = [c for c in clusters if abs(c[1] - lat0) < lat_tol]
    g = []
    for c0, c1 in zip(line, line[1:]):
        gap = c1[0] - c0[0]
        if min_gap <= gap <= max_gap:
            g.append((c0[0], gap))
    return g


def run(outdir, clip, model, t0, t1):
    od = os.path.join(outdir, clip)
    meta = json.load(open(os.path.join(od, "meta.json")))
    sg = np.load(os.path.join(od, "seg.npz"))
    id2 = {int(k): v for k, v in json.loads(str(sg["id2label"])).items()}
    pos = {int(i): k for k, i in enumerate(sg["frame_idx"])}
    if model == "dp2":
        dz = np.load(os.path.join(od, "depthpro2.npz"))
        D, idx, f_full = dz["depth"], dz["frame_idx"], float(dz["f_px"])
    else:
        dz = np.load(os.path.join(od, "moge2.npz"))
        D, idx, f_full = dz["depth"], dz["frame_idx"], float(np.median(dz["fx_px"]))
    f = f_full * D.shape[2] / meta["full_hw"][1]
    rows = []
    for k, i in enumerate(idx):
        t = int(i) / 30.0
        if not (t0 <= t <= t1) or int(i) not in pos:
            continue
        r = frame_pillars(D[k], sg["labels"][pos[int(i)]], id2, f)
        if not r:
            continue
        cl, _ = r
        for near, gap in spacings(cl):
            rows.append((t, near, gap))
    return np.array(rows) if rows else np.zeros((0, 3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--clips", default="F,B")
    ap.add_argument("--win", default="F:0:30,B:0:20")
    ap.add_argument("--near-max", type=float, default=40.0, help="only gaps whose nearer pillar is closer than this")
    a = ap.parse_args()
    wins = {w.split(":")[0]: (float(w.split(":")[1]), float(w.split(":")[2])) for w in a.win.split(",") if w}
    res = {}
    for clip in a.clips.split(","):
        t0, t1 = wins.get(clip, (0, 1e9))
        for model in ("dp2", "moge"):
            g = run(a.outdir, clip, model, t0, t1)
            np.savetxt(os.path.join(a.outdir, f"pillars_{clip}_{model}.csv"), g, delimiter=",", fmt="%.2f", header="t_s,near_fwd_m,gap_m")
            sel = g[g[:, 1] < a.near_max] if len(g) else g
            res[f"{clip}_{model}"] = m.summarize(sel[:, 2]) if len(sel) else None
            s = res[f"{clip}_{model}"]
            print(clip, model, "gaps", len(g), "near<", a.near_max, len(sel),
                  "median %.2f p10 %.2f p90 %.2f" % (s["median"], s["p10"], s["p90"]) if s else "none")
    json.dump(res, open(os.path.join(a.outdir, "pillar_spacing.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
