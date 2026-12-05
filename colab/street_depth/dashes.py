"""Scale check from the dashed lane lines: the repeat length (dash + gap) is a fixed painted distance on South 90th,
so it must read the same in clips F and B, and it can be measured on the satellite.

Per frame: lane-marking pixels are put on the RANSAC road plane (lateral, forward). Lane lines are peaks in the lateral
histogram. For each line, the marking occupancy along the forward axis (5-30 m, 0.1 m bins) is autocorrelated; the first
peak between 5 and 20 m is that line's dash period. Also gives the lane width = lateral distance between adjacent lines.

usage: python dashes.py OUTDIR --clips F,B [--win F:0:30,B:0:20] [--debug F:3.0]
"""
import argparse, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import measure as m

MARK = {"lane marking - general"}
FWD = (5.0, 30.0)
BIN = 0.1


def plane_axes(P, L, id2):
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
    return n, d, x, z


def lines_and_periods(D, L, id2, f):
    h, w = D.shape
    P = m.backproject(D.astype(np.float32), f, w / 2, h / 2)
    ax = plane_axes(P, L, id2)
    if ax is None:
        return [], []
    n, d, x, z = ax
    mk = np.isin(L, m.ids_for(id2, MARK))
    Q = P[mk]
    lat, fw, hgt = m.dot3(Q, x), m.dot3(Q, z), m.dot3(Q, n) + d
    ok = (fw > FWD[0]) & (fw < FWD[1]) & (np.abs(hgt) < 0.3)
    lat, fw = lat[ok], fw[ok]
    if len(lat) < 100:
        return [], []
    hb = np.arange(-20, 20.01, 0.25)
    hist, _ = np.histogram(lat, hb)
    peaks = [i for i in range(1, len(hist) - 1) if hist[i] >= hist[i - 1] and hist[i] > hist[i + 1] and hist[i] >= 40]
    # merge peaks closer than 1.5 m
    centres = []
    for i in sorted(peaks, key=lambda i: -hist[i]):
        c = (hb[i] + hb[i + 1]) / 2
        if all(abs(c - c2) > 1.5 for c2 in centres):
            centres.append(c)
    # refine each centre to the mean lateral position of the marking points within 0.6 m of the peak (sub-bin)
    centres = sorted(float(np.mean(lat[np.abs(lat - c) < 0.6])) for c in centres if (np.abs(lat - c) < 0.6).sum() >= 30)
    periods = []
    nb = int((FWD[1] - FWD[0]) / BIN)
    for c in centres:
        sel = np.abs(lat - c) < 0.4
        if sel.sum() < 60:
            continue
        occ = np.bincount(((fw[sel] - FWD[0]) / BIN).astype(int).clip(0, nb - 1), minlength=nb) > 0
        o = occ.astype(float) - occ.mean()
        ac = np.correlate(o, o, "full")[nb - 1:]
        ac /= ac[0] if ac[0] else 1
        lo, hi = int(5 / BIN), int(20 / BIN)
        k = lo + int(np.argmax(ac[lo:hi]))
        if ac[k] > 0.2 and 0.15 < occ.mean() < 0.7:  # a dashed line, not a solid one or noise
            periods.append((c, k * BIN, float(ac[k]), float(occ.mean())))
    gaps = [b - a for a, b in zip(centres, centres[1:]) if 2.5 < b - a < 5.0]
    return periods, gaps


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
    per, lw = [], []
    for k, i in enumerate(idx):
        t = int(i) / 30.0
        if not (t0 <= t <= t1) or int(i) not in pos:
            continue
        p, g = lines_and_periods(D[k], sg["labels"][pos[int(i)]], id2, f)
        per += [(t,) + q for q in p]
        lw += [(t, v) for v in g]
    return np.array(per).reshape(-1, 5), np.array(lw).reshape(-1, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--clips", default="F,B")
    ap.add_argument("--win", default="F:0:30,B:0:20")
    ap.add_argument("--models", default="dp2,moge")
    a = ap.parse_args()
    wins = {w.split(":")[0]: (float(w.split(":")[1]), float(w.split(":")[2])) for w in a.win.split(",") if w}
    res = {}
    for clip in a.clips.split(","):
        t0, t1 = wins.get(clip, (0, 1e9))
        for model in a.models.split(","):
            per, lw = run(a.outdir, clip, model, t0, t1)
            np.savetxt(os.path.join(a.outdir, f"dashes_{clip}_{model}.csv"), per, delimiter=",", fmt="%.3f",
                       header="t_s,line_lat_m,period_m,autocorr,duty")
            res[f"{clip}_{model}"] = {"dash_period": m.summarize(per[:, 2]) if len(per) else None,
                                      "lane_width_from_lines": m.summarize(lw[:, 1]) if len(lw) else None,
                                      "frames_with_period": int(len(set(per[:, 0]))) if len(per) else 0}
            r = res[f"{clip}_{model}"]
            dp, lwd = r["dash_period"], r["lane_width_from_lines"]
            print(clip, model, "period", "n=%d median %.2f p10 %.2f p90 %.2f duty %.2f" % (dp["n"], dp["median"], dp["p10"], dp["p90"],
                  np.median(per[:, 4])) if dp else None,
                  "| lane width", "n=%d median %.2f p10 %.2f p90 %.2f" % (lwd["n"], lwd["median"], lwd["p10"], lwd["p90"]) if lwd else None)
    json.dump(res, open(os.path.join(a.outdir, "dash_scale.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
