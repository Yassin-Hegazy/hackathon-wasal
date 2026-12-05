"""Measurements + checks from the GPU outputs (runs locally, CPU). See colab/PLAN.md §4–6.

usage: python measure.py OUTDIR [--clips F,B,H] [--fwd 12,30]
OUTDIR is the downloaded run folder holding <clip>/{depthpro2,moge2,seg,det}.npz + meta.json.
Writes OUTDIR/measurements_<clip>.csv (per frame), OUTDIR/street_measurements.json, OUTDIR/QA.md.
"""
import argparse, json, os, sys
import numpy as np

DRIVABLE = {"road", "lane marking - general", "lane marking - crosswalk", "crosswalk - plain",
            "manhole", "pothole", "catch basin"}
VEHICLE = {"car", "bus", "truck", "motorcycle", "other vehicle", "trailer", "caravan",
           "wheeled slow", "motorcyclist", "bicyclist"}
BOUNDARY = {"curb", "curb cut", "sidewalk", "barrier", "guard rail", "fence", "wall", "terrain",
            "vegetation", "pedestrian area", "parking", "service lane", "bridge", "pole",
            "utility pole", "street light", "building"}
CURB = {"curb"}
CAR_W = (1.70, 1.80, 1.90)  # assumed typical car width, m (C6 range)


def load(odir, name):
    p = os.path.join(odir, name)
    return dict(np.load(p, allow_pickle=False)) if os.path.exists(p) else None


def ids_for(id2label, names):
    return np.array(sorted(k for k, v in id2label.items() if v.strip().lower() in names), dtype=np.int64)


def dot3(P, v):
    """P[..., 3] . v without BLAS (numpy's matmul on (N,3)@(3,) is pathologically slow on this Windows build)."""
    return P[..., 0] * v[0] + P[..., 1] * v[1] + P[..., 2] * v[2]


def backproject(depth, f, cx, cy):
    h, w = depth.shape
    u, v = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    Z = depth.astype(np.float32)
    return np.stack([(u - cx) * Z / f, (v - cy) * Z / f, Z], -1)  # camera frame: x right, y down, z fwd


def fit_plane(P, iters=300, thr=0.05, rng=np.random.default_rng(0)):
    """RANSAC plane n·p + d = 0 with n pointing 'up' (negative camera y)."""
    if len(P) < 200:
        return None
    best, best_in = None, 0
    for _ in range(iters):
        s = P[rng.choice(len(P), 3, replace=False)]
        n = np.cross(s[1] - s[0], s[2] - s[0])
        nn = np.linalg.norm(n)
        if nn < 1e-6:
            continue
        n /= nn
        d = -float(dot3(s[0], n))
        inl = np.abs(dot3(P, n) + d) < thr
        k = inl.sum()
        if k > best_in:
            best_in, best = k, inl
    Q = P[best]
    c = Q.mean(0)
    n = np.linalg.eigh(np.cov((Q - c).T.astype(np.float64)))[1][:, 0]
    if n[1] > 0:
        n = -n
    return n, -float(dot3(c, n)), best_in / len(P)


def edges_in_slice(lat_drv, lat_bnd, binw=0.2, n_min=15, span=30.0):
    """Walk outward from the camera (lat=0) and stop at the first bin where boundary pixels
    outnumber drivable ones (and there are at least n_min of them). Returns (left, right)."""
    bins = np.arange(-span, span + binw, binw)
    hd, _ = np.histogram(lat_drv, bins)
    hb, _ = np.histogram(lat_bnd, bins)
    mid = (bins[:-1] + bins[1:]) / 2
    i0 = np.searchsorted(mid, 0.0)
    right = left = None
    for i in range(i0, len(mid)):
        if hb[i] >= n_min and hb[i] > hd[i]:
            right = mid[i]
            break
    for i in range(i0 - 1, -1, -1):
        if hb[i] >= n_min and hb[i] > hd[i]:
            left = mid[i]
            break
    return left, right


def width_series(depth, labels, id2label, f, cx, cy, fwd=(12, 30)):
    """Per-frame carriageway width (m), camera height (m), curb height (m)."""
    drv = ids_for(id2label, DRIVABLE | VEHICLE)
    road_only = ids_for(id2label, DRIVABLE)
    bnd = ids_for(id2label, BOUNDARY)
    curb = ids_for(id2label, CURB)
    rows = []
    for t in range(len(depth)):
        P = backproject(depth[t], f, cx, cy)
        L = labels[t]
        Z = P[..., 2]
        ok = (Z > 2) & (Z < 60)
        m_road = np.isin(L, road_only) & ok & (Z < 30)
        pl = fit_plane(P[m_road][:: max(1, m_road.sum() // 20000)])
        if pl is None:
            rows.append([t, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan])
            continue
        n, d, inl_frac = pl
        cam_h = abs(d)
        x_ax = np.array([1.0, 0, 0]) - n[0] * n
        x_ax /= np.linalg.norm(x_ax)
        z_ax = np.cross(x_ax, n)  # forward along the ground
        if z_ax[2] < 0:
            z_ax = -z_ax
        lat = dot3(P, x_ax)
        fw = dot3(P, z_ax)
        hgt = dot3(P, n) + d
        sl = ok & (fw > fwd[0]) & (fw < fwd[1]) & (np.abs(hgt) < 3.0)
        m_drv = sl & np.isin(L, drv)
        m_bnd = sl & np.isin(L, bnd) & (hgt < 1.5)
        left, right = edges_in_slice(lat[m_drv], lat[m_bnd])
        width = (right - left) if (left is not None and right is not None) else np.nan
        m_curb = ok & np.isin(L, curb) & (fw > 3) & (fw < 20)
        curb_h = float(np.median(hgt[m_curb])) if m_curb.sum() > 50 else np.nan
        rows.append([t, width, np.nan if left is None else left, np.nan if right is None else right,
                     cam_h, curb_h, inl_frac])
    return np.array(rows, dtype=float)  # t, width, left, right, cam_h, curb_h, plane_inlier_frac


def car_widths(det, dp2_depth, dp2_idx, f_full, full_w, save_w):
    """C6: car width implied by (box width px, depth, focal). Rear-facing cars near the image centre."""
    s = save_w / full_w
    out = []
    rows = det["rows"]
    names = json.loads(str(det["class_names"]))
    car_ids = {int(k) for k, v in names.items() if v == "car"}
    pos = {int(i): k for k, i in enumerate(dp2_idx)}
    for r in rows:
        fi, x1, y1, x2, y2, conf, cid, tid = r
        if int(cid) not in car_ids or conf < 0.6 or int(fi) not in pos:
            continue
        cxb = (x1 + x2) / 2 / full_w
        bw, bh = x2 - x1, y2 - y1
        if not (0.3 < cxb < 0.7) or not (0.8 < bw / max(bh, 1) < 1.9):
            continue  # off-centre or seen side-on
        D = dp2_depth[pos[int(fi)]]
        xs, ys = slice(int(x1 * s), int(x2 * s)), slice(int((y1 + 0.4 * bh) * s), int(y2 * s))
        z = D[ys, xs].astype(float)
        z = z[(z > 1) & (z < 25)]
        if z.size < 20:
            continue
        out.append(bw * np.percentile(z, 30) / f_full)
    return np.array(out)


def pedestrians_in_road(det, labels, seg_idx, id2label, full_w, save_w, min_run=5):
    names = json.loads(str(det["class_names"]))
    person = {int(k) for k, v in names.items() if v == "person"}
    road = ids_for(id2label, DRIVABLE)
    side = ids_for(id2label, {"sidewalk", "curb", "pedestrian area", "curb cut"})
    s = save_w / full_w
    pos = {int(i): k for k, i in enumerate(seg_idx)}
    hits = {}
    for fi, x1, y1, x2, y2, conf, cid, tid in det["rows"]:
        if int(cid) not in person or int(fi) not in pos:
            continue
        L = labels[pos[int(fi)]]
        u = int(np.clip((x1 + x2) / 2 * s, 0, L.shape[1] - 1))
        v = int(np.clip(y2 * s - 2, 0, L.shape[0] - 1))
        patch = L[max(0, v - 2): v + 1, max(0, u - 3): u + 4].ravel()
        on_road = np.isin(patch, road).mean() > 0.5 and not np.isin(patch, side).any()
        hits.setdefault(int(tid), []).append((int(fi), bool(on_road)))
    flagged = []
    for tid, seq in hits.items():
        seq.sort()
        run = best = 0
        for _, r in seq:
            run = run + 1 if r else 0
            best = max(best, run)
        if best >= min_run:
            flagged.append({"tracker_id": tid, "frames": [f for f, r in seq if r], "max_run": best})
    return flagged


def track_counts(det):
    names = json.loads(str(det["class_names"]))
    out = {}
    for cid in np.unique(det["rows"][:, 6]).astype(int):
        tids = np.unique(det["rows"][det["rows"][:, 6] == cid, 7])
        out[names[str(cid)] if str(cid) in names else str(cid)] = int(len(tids))
    return out


def summarize(x):
    x = x[np.isfinite(x)]
    if not len(x):
        return None
    return {"median": float(np.median(x)), "mean": float(x.mean()), "std": float(x.std()),
            "p10": float(np.percentile(x, 10)), "p90": float(np.percentile(x, 90)), "n": int(len(x))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--clips", default="F,B,H")
    ap.add_argument("--fwd", default="12,30")
    ap.add_argument("--t0", type=float, default=0.0, help="window start (s) for widths")
    ap.add_argument("--t1", type=float, default=1e9, help="window end (s)")
    ap.add_argument("--win", default="", help="per-clip windows, e.g. F:11:21,B:0:20 (overrides --t0/--t1)")
    a = ap.parse_args()
    fwd = tuple(float(v) for v in a.fwd.split(","))
    wins = {w.split(":")[0]: (float(w.split(":")[1]), float(w.split(":")[2])) for w in a.win.split(",") if w}
    res = {}
    for clip in a.clips.split(","):
        od = os.path.join(a.outdir, clip)
        if not os.path.isdir(od):
            continue
        meta = json.load(open(os.path.join(od, "meta.json")))
        dp2, moge, seg, det = (load(od, n) for n in ("depthpro2.npz", "moge2.npz", "seg.npz", "det.npz"))
        H, W = meta["full_hw"]
        t0, t1 = wins.get(clip, (a.t0, a.t1))
        r = {"clip": meta["clip"], "window_s": [t0, min(t1, 999.0)], "meta": {k: v for k, v in meta.items() if not k.endswith("_error")},
             "errors": [k for k in meta if k.endswith("_error")]}
        if dp2 is not None and seg is not None:
            id2label = {int(k): v for k, v in json.loads(str(seg["id2label"])).items()}
            D, f_full = dp2["depth"], float(dp2["f_px"])
            sw = D.shape[2]
            s = sw / W
            assert np.array_equal(dp2["frame_idx"], seg["frame_idx"]), "frame index mismatch"
            ws = width_series(D, seg["labels"], id2label, f_full * s, sw / 2, D.shape[1] / 2, fwd)
            tsec = dp2["frame_idx"][ws[:, 0].astype(int)] / 30.0
            win = (tsec >= t0) & (tsec <= t1)
            np.savetxt(os.path.join(a.outdir, f"measurements_{clip}.csv"),
                       np.column_stack([tsec, ws[:, 1:]]), delimiter=",", fmt="%.3f",
                       header="t_s,width_m,left_m,right_m,cam_height_m,curb_height_m,plane_inlier_frac")
            r["f_px_dp2"] = f_full
            r["width_dp2"] = summarize(ws[win, 1])
            r["cam_height_dp2"] = summarize(ws[win, 4])
            r["curb_height_dp2"] = summarize(ws[win, 5])
            if det is not None:
                cw = car_widths(det, D, dp2["frame_idx"], f_full, W, sw)
                r["car_width_dp2"] = summarize(cw)
                r["counts"] = track_counts(det)
                r["ped_in_road"] = pedestrians_in_road(det, seg["labels"], seg["frame_idx"], id2label, W, sw)
            # C6 sensitivity: if the true car width is c, the scale is off by c / measured.
            if r.get("car_width_dp2") and r.get("width_dp2"):
                m = r["car_width_dp2"]["median"]
                r["width_rescaled_by_car"] = {str(c): r["width_dp2"]["median"] * c / m for c in CAR_W}
            if moge is not None:
                pos = {int(i): k for k, i in enumerate(seg["frame_idx"])}
                sel = [pos[int(i)] for i in moge["frame_idx"] if int(i) in pos]
                fx = float(np.median(moge["fx_px"]))
                Dm = moge["depth"]
                wm = width_series(Dm, seg["labels"][sel], id2label, fx * s, sw / 2, Dm.shape[1] / 2, fwd)
                tm = moge["frame_idx"] / 30.0
                wmin = (tm >= t0) & (tm <= t1)
                r["f_px_moge_median"] = fx
                r["width_moge"] = summarize(wm[wmin, 1])
                r["cam_height_moge"] = summarize(wm[wmin, 4])
                road = ids_for(id2label, DRIVABLE)
                ratios = []
                for k, i in enumerate(moge["frame_idx"]):
                    j = int(np.where(dp2["frame_idx"] == i)[0][0])
                    m = np.isin(seg["labels"][pos[int(i)]], road) & (D[j] > 5) & (D[j] < 40) & (Dm[k] > 0)
                    if m.sum() > 200:
                        ratios.append(np.median(D[j][m].astype(float) / Dm[k][m].astype(float)))
                r["road_depth_ratio_dp2_over_moge"] = summarize(np.array(ratios))
        res[clip] = r
    json.dump(res, open(os.path.join(a.outdir, "street_measurements_raw.json"), "w"), indent=1)
    print(json.dumps(res, indent=1)[:6000])


if __name__ == "__main__":
    main()
