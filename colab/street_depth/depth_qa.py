"""Depth accuracy QA (local, CPU): how good is a depth source, without ground truth?

For one or more depth sources over the same frames and poses (DA3 raw, and the splat's fused depth from gs_train_v4),
on static pixels only (no sky, nothing ever labelled vehicle/person):

1. Multi-view consistency: back-project frame i with its depth, project into frame j = i+2 and i+4, compare with
   frame j's own depth there. Median relative error, share within 5% / 10%. A metric depth that is right agrees
   with itself across views; errors from occlusion hit every source alike.
2. Road flatness: RANSAC plane through the road points (4-20 m) of every 5-frame window; median |residual| in cm.
3. Camera height above that local road plane: median and spread across windows. A dashcam doesn't move up and down,
   so the spread is depth noise (and the median is the scale check against a known mount height).
4. Station length: elevated points (6-25 m above the road, labelled bridge/building) binned per 1 m along the track;
   the station is the longest run whose overhead structure spans > --station-span m across. Compared with the
   102.64 m measured on Google satellite, this gives the scale error of the source.

usage: python depth_qa.py PRED.npz SEG.npz [--fused fused_depth.npz] [--out qa.json]
"""
import argparse, json
import numpy as np
from PIL import Image

DYN = {"car", "bus", "truck", "motorcycle", "bicycle", "person", "bicyclist", "motorcyclist", "other rider",
       "other vehicle", "trailer", "caravan", "on rails", "boat", "wheeled slow", "ego vehicle"}
ROAD = {"road", "lane marking - general", "lane marking - crosswalk", "crosswalk - plain", "manhole"}
OVER = {"bridge"}
STATION_LEN_SAT = 102.64


def labels_for(sg, id2, src_idx, h, w):
    out = []
    for s in src_idx:
        k = int(np.argmin(np.abs(sg["frame_idx"] - s)))
        out.append(np.asarray(Image.fromarray(sg["labels"][k].astype(np.uint16)).resize((w, h), Image.NEAREST)))
    return np.stack(out)


def backproject(D, K, c2w, ys, xs):
    z = D[ys, xs]
    x = (xs - K[0, 2]) / K[0, 0] * z
    y = (ys - K[1, 2]) / K[1, 1] * z
    return (c2w[:3, :3] @ np.stack([x, y, z]) + c2w[:3, 3:4]).T, z


def consistency(D, K, w2c, c2w, static, valid, gaps=(2, 4), step=4):
    N, h, w = D.shape
    ys, xs = np.mgrid[0:h:step, 0:w:step]
    ys, xs = ys.ravel(), xs.ravel()
    errs = {g: [] for g in gaps}
    for i in range(N):
        sel = static[i][ys, xs] & valid[i][ys, xs] & (D[i][ys, xs] > 2) & (D[i][ys, xs] < 30)
        if sel.sum() < 50:
            continue
        P, _ = backproject(D[i], K[i], c2w[i], ys[sel], xs[sel])
        for g in gaps:
            j = i + g
            if j >= N:
                continue
            pc = (w2c[j][:3, :3] @ P.T + w2c[j][:3, 3:4]).T
            zj = pc[:, 2]
            u = np.round(K[j, 0, 0] * pc[:, 0] / zj + K[j, 0, 2]).astype(int)
            v = np.round(K[j, 1, 1] * pc[:, 1] / zj + K[j, 1, 2]).astype(int)
            ok = (zj > 0.5) & (u >= 0) & (u < w) & (v >= 0) & (v < h)
            u, v, zj = u[ok], v[ok], zj[ok]
            ok2 = static[j][v, u] & valid[j][v, u]
            d = D[j][v[ok2], u[ok2]]
            errs[g].append(np.abs(zj[ok2] - d) / np.maximum(d, 1e-3))
    out = {}
    for g in gaps:
        e = np.concatenate(errs[g])
        out[f"gap{g}"] = dict(median_rel_err=round(float(np.median(e)), 4), within_5pct=round(float((e < 0.05).mean()), 3),
                              within_10pct=round(float((e < 0.10).mean()), 3), n=int(e.size))
    return out


def fit_plane(P, rng, iters=200, thr=0.06):
    best = None
    for _ in range(iters):
        s3 = P[rng.choice(len(P), 3, replace=False)]
        n = np.cross(s3[1] - s3[0], s3[2] - s3[0])
        if np.linalg.norm(n) < 1e-9:
            continue
        n /= np.linalg.norm(n)
        d = -n @ s3[0]
        inl = np.abs(P @ n + d) < thr
        if best is None or inl.sum() > best[2].sum():
            best = (n, d, inl)
    Q = P[best[2]]
    c = Q.mean(0)
    n = np.linalg.eigh(np.cov((Q - c).T))[1][:, 0]
    return n, -n @ c


def road_and_height(D, K, c2w, road, valid, win=5, step=3):
    N, h, w = D.shape
    ys, xs = np.mgrid[0:h:step, 0:w:step]
    ys, xs = ys.ravel(), xs.ravel()
    rng = np.random.default_rng(0)
    res, hts, planes = [], [], []
    for i0 in range(0, N - win + 1, 2):
        P = []
        for i in range(i0, i0 + win):
            sel = road[i][ys, xs] & valid[i][ys, xs] & (D[i][ys, xs] > 4) & (D[i][ys, xs] < 20)
            if sel.sum():
                P.append(backproject(D[i], K[i], c2w[i], ys[sel], xs[sel])[0])
        if not P:
            continue
        P = np.concatenate(P)
        if len(P) < 300:
            continue
        P = P[rng.choice(len(P), min(len(P), 20000), replace=False)]
        n, d = fit_plane(P, rng)
        cam = c2w[i0 + win // 2][:3, 3]
        if cam @ n + d < 0:
            n, d = -n, -d
        r = np.abs(P @ n + d)
        res.append(float(np.median(r[r < 0.5])))
        hts.append(float(cam @ n + d))
        planes.append((i0 + win // 2, n, d))
    hts = np.array(hts)
    return dict(road_resid_cm_median=round(100 * float(np.median(res)), 2),
                cam_height_m=dict(median=round(float(np.median(hts)), 3), std=round(float(hts.std()), 3),
                                  mad=round(float(np.median(np.abs(hts - np.median(hts)))), 3),
                                  p10=round(float(np.percentile(hts, 10)), 3), p90=round(float(np.percentile(hts, 90)), 3),
                                  robust_cv=round(float(1.4826 * np.median(np.abs(hts - np.median(hts))) / np.median(hts)), 3),
                                  n_windows=int(len(hts)), per_window=[round(float(x), 2) for x in hts])), planes


def station_length(D, K, c2w, over, valid, planes, span=18.0, step=3, max_range=70.0):
    N, h, w = D.shape
    cam = c2w[:, :3, 3]
    mid = [p[0] for p in planes]
    ys, xs = np.mgrid[0:h:step, 0:w:step]
    ys, xs = ys.ravel(), xs.ravel()
    n_up = np.mean([p[1] for p in planes], 0); n_up /= np.linalg.norm(n_up)
    f = cam[-1] - cam[0]; f -= (f @ n_up) * n_up; f /= np.linalg.norm(f)
    r = np.cross(f, n_up)
    o = cam[0]
    S, L = [], []
    for i in range(N):
        sel = over[i][ys, xs] & valid[i][ys, xs] & (D[i][ys, xs] > 2) & (D[i][ys, xs] < max_range)
        if not sel.any():
            continue
        P = backproject(D[i], K[i], c2w[i], ys[sel], xs[sel])[0]
        k = int(np.argmin(np.abs(np.array(mid) - i)))
        _, n, d = planes[k]
        hgt = P @ n + d
        m = (hgt > 6) & (hgt < 25)
        S.append((P[m] - o) @ f); L.append((P[m] - o) @ r)
    S, L = np.concatenate(S), np.concatenate(L)
    s0, s1 = np.floor(S.min()), np.ceil(S.max())
    bins = np.arange(s0, s1 + 1, 1.0)
    idx = np.digitize(S, bins) - 1
    ext = np.zeros(len(bins))
    for b in range(len(bins)):
        Lb = L[idx == b]
        if Lb.size >= 30:
            ext[b] = np.percentile(Lb, 97) - np.percentile(Lb, 3)
    wide = ext > span
    # longest run of wide bins, bridging gaps up to 2 m
    best, cur, start, gap, bstart = 0, 0, None, 0, None
    for b, wv in enumerate(wide):
        if wv:
            if start is None:
                start = b
            cur = b - start + 1
            gap = 0
            if cur > best:
                best, bstart = cur, start
        elif start is not None:
            gap += 1
            if gap > 2:
                start, gap = None, 0
    cam_s = (cam - o) @ f
    return dict(length_m=float(best), s_range_m=[float(bins[bstart]), float(bins[bstart] + best)] if bstart is not None else None,
                camera_s_range_m=[round(float(cam_s.min()), 1), round(float(cam_s.max()), 1)], span_threshold_m=span,
                lateral_extent_profile=[round(float(e), 1) for e in ext])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pred")
    ap.add_argument("seg")
    ap.add_argument("--fused", default="")
    ap.add_argument("--alpha-min", type=float, default=0.9)
    ap.add_argument("--station-span", type=float, default=18.0)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    P = np.load(a.pred)
    Dda3 = P["depth"].astype(np.float32)
    N, h, w = Dda3.shape
    w2c = np.tile(np.eye(4), (N, 1, 1)); w2c[:, :3, :4] = P["exts"]
    c2w = np.linalg.inv(w2c)
    K = P["ixts"].astype(np.float64)
    sg = np.load(a.seg)
    id2 = {int(k): v.lower() for k, v in json.loads(str(sg["id2label"])).items()}
    Lb = labels_for(sg, id2, P["src_idx"], h, w)
    ids = lambda S: [k for k, v in id2.items() if v in S]
    sky = np.isin(Lb, ids({"sky"}))
    dyn = np.isin(Lb, ids(DYN))
    from scipy import ndimage
    dyn = np.stack([ndimage.binary_dilation(m, iterations=3) for m in dyn])
    static = ~sky & ~dyn
    road = np.isin(Lb, ids(ROAD)) & ~dyn
    over = np.isin(Lb, ids(OVER))
    srcs = {"da3": Dda3}
    valid = np.ones_like(static)
    if a.fused:
        F = np.load(a.fused)
        Dfu = F["depth"].astype(np.float32)
        assert Dfu.shape == Dda3.shape, (Dfu.shape, Dda3.shape)
        valid = F["alpha"].astype(np.float32) > a.alpha_min
        srcs["fused"] = Dfu
    out = {"pred": a.pred, "fused": a.fused or None, "n_frames": int(N), "res": [h, w],
           "static_share": round(float((static & valid).mean()), 3)}
    for name, D in srcs.items():
        r = {"consistency": consistency(D, K, w2c, c2w, static, valid)}
        rh, planes = road_and_height(D, K, c2w, road, valid)
        r.update(rh)
        st = station_length(D, K, c2w, over, valid, planes, span=a.station_span)
        r["station"] = st
        # only a scale check when the whole station is in view: the wide run must end well before the camera track does
        st["truncated"] = bool(st["s_range_m"] is None or st["s_range_m"][1] > st["camera_s_range_m"][1] - 40)
        if st["length_m"] > 0 and not st["truncated"]:
            r["scale_vs_satellite"] = round(STATION_LEN_SAT / st["length_m"], 3)
        steps = np.linalg.norm(np.diff(c2w[:, :3, 3], axis=0), axis=1)
        # a step far above the typical one is a pose failure (DA3 chunk seam), not driving: report it, leave it out
        jump = steps > 5 * np.median(steps)
        r["pose_jumps"] = [{"after_frame": int(i), "m": round(float(steps[i]), 1)} for i in np.where(jump)[0]]
        r["path_length_m"] = round(float(steps[~jump].sum()), 1)
        if jump.any():
            st["truncated"] = True  # the along-track axis is not trustworthy across a seam
            r.pop("scale_vs_satellite", None)
        out[name] = r
        prof = st.pop("lateral_extent_profile")
        print(name, json.dumps({k: v for k, v in r.items()}, indent=1), flush=True)
        st["lateral_extent_profile"] = prof
    if a.out:
        json.dump(out, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
