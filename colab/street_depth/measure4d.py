"""Bird's-eye measurement from the fused DA3 reconstruction (local, CPU).

All frames' labelled pixels are back-projected with DA3 metric depth + poses into one world frame, then onto the road
plane: s = along-track (driving direction), l = cross-track (right positive). A label raster (0.1 m cells, majority vote)
gives, per 1 m of road: the carriageway edges (drivable span around the camera's lateral position, bounded by curb /
barrier / sidewalk / median cells) and the lane-line positions (peaks of lane-marking density). Writes:
  OUT/measure4d.json, OUT/birdseye_labels.png, OUT/birdseye_rgb.png, OUT/width_along_track.csv

usage: python measure4d.py OUT4D_TAG_DIR MASKS_DIR(with seg.npz) [--s-window 0:80]
"""
import argparse, json, os
import numpy as np
from PIL import Image

DRV = {"road", "lane marking - general", "lane marking - crosswalk", "crosswalk - plain", "bike lane", "service lane",
       "manhole", "pothole", "catch basin"}
VEH = {"car", "bus", "truck", "motorcycle", "other vehicle", "trailer", "caravan"}
BND = {"curb", "curb cut", "sidewalk", "barrier", "guard rail", "fence", "wall", "terrain", "parking", "pedestrian area",
       "traffic island", "vegetation", "bridge", "pole", "utility pole"}
LANE = {"lane marking - general"}
CELL = 0.1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tagdir")
    ap.add_argument("maskdir")
    ap.add_argument("--s-window", default="", help="along-track window in m for the summary, e.g. 20:70")
    ap.add_argument("--max-range", type=float, default=30.0, help="use pixels closer than this (m)")
    a = ap.parse_args()
    P = np.load(os.path.join(a.tagdir, "da3_pred.npz"))
    D, E, K, src, IM = P["depth"].astype(np.float32), P["exts"], P["ixts"], P["src_idx"], P["image"]
    N, h, w = D.shape
    sg = np.load(os.path.join(a.maskdir, "seg.npz"))
    id2 = {int(k): v.lower() for k, v in json.loads(str(sg["id2label"])).items()}
    cls = {"drv": [k for k, v in id2.items() if v in DRV], "veh": [k for k, v in id2.items() if v in VEH],
           "bnd": [k for k, v in id2.items() if v in BND], "lane": [k for k, v in id2.items() if v in LANE]}
    w2c = np.tile(np.eye(4), (N, 1, 1)); w2c[:, :3, :4] = E
    c2w = np.linalg.inv(w2c)
    cam = c2w[:, :3, 3]
    pts, lab, rgb = [], [], []
    ys, xs = np.mgrid[0:h:2, 0:w:2]
    for i in range(N):
        k = int(np.argmin(np.abs(sg["frame_idx"] - src[i])))
        L = np.asarray(Image.fromarray(sg["labels"][k].astype(np.uint16)).resize((w, h), Image.NEAREST))[ys, xs]
        z = D[i][ys, xs]
        m = (z > 1.5) & (z < a.max_range)
        x = (xs - K[i, 0, 2]) / K[i, 0, 0] * z
        y = (ys - K[i, 1, 2]) / K[i, 1, 1] * z
        pc = np.stack([x[m], y[m], z[m], np.ones(m.sum())], 1)
        pts.append((c2w[i] @ pc.T).T[:, :3]); lab.append(L[m]); rgb.append(IM[i][ys, xs][m])
    pts, lab, rgb = np.concatenate(pts), np.concatenate(lab), np.concatenate(rgb)
    # road plane from drivable points (RANSAC + refine)
    R = pts[np.isin(lab, cls["drv"])]
    rng = np.random.default_rng(0)
    best = None
    sub = R[rng.choice(len(R), min(len(R), 200000), replace=False)]
    for _ in range(300):
        s3 = sub[rng.choice(len(sub), 3, replace=False)]
        n = np.cross(s3[1] - s3[0], s3[2] - s3[0])
        if np.linalg.norm(n) < 1e-9:
            continue
        n /= np.linalg.norm(n); d = -n @ s3[0]
        inl = np.abs(sub @ n + d) < 0.08
        if best is None or inl.sum() > best[2].sum():
            best = (n, d, inl)
    Q = sub[best[2]]; c = Q.mean(0)
    n = np.linalg.eigh(np.cov((Q - c).T))[1][:, 0]
    if (cam.mean(0) - c) @ n < 0:
        n = -n
    d = -n @ c
    f = cam[-1] - cam[0]; f -= (f @ n) * n; f /= np.linalg.norm(f)
    r = np.cross(f, n)  # right-hand side of the driving direction (n up)
    o = cam[0] - (cam[0] @ n + d) * n
    s = (pts - o) @ f; l = (pts - o) @ r; hgt = pts @ n + d
    cs = (cam - o) @ f; cl = (cam - o) @ r
    cam_h = cam @ n + d
    # curvilinear frame: lateral offset relative to the (smoothed) camera track, so a gently curving road stays straight
    order = np.argsort(cs)
    k_ = 5
    cl_s = np.convolve(np.pad(cl[order], k_ // 2, mode="edge"), np.ones(k_) / k_, "valid")
    l = l - np.interp(s, cs[order], cl_s)
    cl = cl - np.interp(cs, cs[order], cl_s)
    keep = np.abs(hgt) < 1.0
    s, l, lab, rgb = s[keep], l[keep], lab[keep], rgb[keep]
    smin, smax = np.floor(s.min()), np.ceil(s.max())
    lmin, lmax = -22.0, 12.0
    ns, nl = int((smax - smin) / CELL), int((lmax - lmin) / CELL)
    ii = ((s - smin) / CELL).astype(int); jj = ((l - lmin) / CELL).astype(int)
    ok = (ii >= 0) & (ii < ns) & (jj >= 0) & (jj < nl)
    ii, jj, lab, rgb = ii[ok], jj[ok], lab[ok], rgb[ok]
    votes = {}
    for name in ("drv", "veh", "bnd", "lane"):
        mm = np.isin(lab, cls[name])
        votes[name] = np.bincount(ii[mm] * nl + jj[mm], minlength=ns * nl).reshape(ns, nl).astype(np.float32)
    tot = sum(votes.values()) + 1e-6
    drv = (votes["drv"] + votes["veh"] + votes["lane"]) / tot > 0.5
    bnd = votes["bnd"] / tot > 0.5
    lane = votes["lane"] > 0
    # RGB mosaic
    cnt = np.bincount(ii * nl + jj, minlength=ns * nl)
    mos = np.zeros((ns * nl, 3))
    for ch in range(3):
        mos[:, ch] = np.bincount(ii * nl + jj, weights=rgb[:, ch].astype(float), minlength=ns * nl) / np.maximum(cnt, 1)
    mos = mos.reshape(ns, nl, 3).astype(np.uint8)
    # per 1 m of road: edges around the camera's lateral position
    rows = []
    step = int(1.0 / CELL)
    agg = int(4.0 / CELL)  # aggregate 4 m of road per slice: the fused points land in scan-line stripes
    for i0 in range(0, ns - step, step):
        sc = smin + (i0 + step / 2) * CELL
        k = int(np.argmin(np.abs(cs - sc)))
        if abs(cs[k] - sc) > 3:
            continue
        j0 = int((cl[k] - lmin) / CELL)
        a0, a1 = max(0, i0 + step // 2 - agg // 2), min(ns, i0 + step // 2 + agg // 2)
        vd = (votes["drv"] + votes["veh"] + votes["lane"])[a0:a1].sum(0)
        vb = votes["bnd"][a0:a1].sum(0)
        vb = np.convolve(vb, np.ones(3), "same")
        dcol = (vd > 0) & (vd >= vb)
        bcol = (vb > 2) & (vb > vd)
        if not (0 <= j0 < nl) or not dcol[max(0, j0 - 3):j0 + 4].any():
            continue
        # walk left / right from the camera across drivable cells; stop at a boundary or at >1.5 m of unknown
        def walk(dirn):
            j, gap = j0, 0
            last = j0
            while 0 <= j + dirn < nl:
                j += dirn
                if bcol[j]:
                    return last
                if dcol[j]:
                    last, gap = j, 0
                else:
                    gap += 1
                    if gap > 25:
                        return None
            return None
        jl, jr = walk(-1), walk(+1)
        lcol = lane[i0:i0 + step].any(0)
        rows.append((sc, cl[k], None if jl is None else lmin + jl * CELL, None if jr is None else lmin + (jr + 1) * CELL,
                     float(cam_h[k])))
    arr = np.array([(a_, b_, np.nan if c_ is None else c_, np.nan if d_ is None else d_, e_) for a_, b_, c_, d_, e_ in rows])
    width = arr[:, 3] - arr[:, 2]
    # lane-line positions: lane-marking density across l, within the summary window
    s_lo, s_hi = (float(v) for v in a.s_window.split(":")) if a.s_window else (smin, smax)
    win_i = slice(int((s_lo - smin) / CELL), int((s_hi - smin) / CELL))
    prof = votes["lane"][win_i].sum(0)
    prof_s = np.convolve(prof, np.ones(3) / 3, "same")
    peaks = [j for j in range(2, nl - 2) if prof_s[j] == prof_s[j - 2:j + 3].max() and prof_s[j] > 0.15 * prof_s.max()]
    merged = []
    for j in peaks:
        if not merged or j - merged[-1] > 15:
            merged.append(j)
    lane_l = [lmin + (j + 0.5) * CELL for j in merged]
    spac = np.diff(lane_l)
    sel = (arr[:, 0] >= s_lo) & (arr[:, 0] <= s_hi) & np.isfinite(width)
    res = {"n_frames": int(N), "path_length_m": float(np.linalg.norm(np.diff(cam, axis=0), axis=1).sum()),
           "cam_height_m_median": float(np.median(cam_h)), "s_window_m": [s_lo, s_hi],
           "width_m": {"median": float(np.median(width[sel])), "p10": float(np.percentile(width[sel], 10)),
                       "p90": float(np.percentile(width[sel], 90)), "n_1m_slices": int(sel.sum())} if sel.any() else None,
           "lane_lines_l_m": [round(v, 2) for v in lane_l], "lane_spacings_m": [round(v, 2) for v in spac],
           "left_edge_l_median": float(np.nanmedian(arr[sel, 2])) if sel.any() else None,
           "right_edge_l_median": float(np.nanmedian(arr[sel, 3])) if sel.any() else None}
    np.savetxt(os.path.join(a.tagdir, "width_along_track.csv"), np.column_stack([arr, width]), delimiter=",", fmt="%.3f",
               header="s_m,cam_l_m,left_edge_l_m,right_edge_l_m,cam_height_m,width_m")
    # images: s runs bottom->top (driving up the page), l left->right
    labimg = np.zeros((ns, nl, 3), np.uint8)
    labimg[drv] = (70, 70, 80); labimg[bnd] = (220, 180, 60); labimg[lane] = (255, 255, 255)
    for name, img in (("birdseye_labels.png", labimg), ("birdseye_rgb.png", mos)):
        im = img[::-1].copy()
        k_ = ((cs - smin) / CELL).astype(int); j_ = ((cl - lmin) / CELL).astype(int)
        for a1, b1 in zip(k_, j_):
            if 0 <= a1 < ns and 0 <= b1 < nl:
                im[ns - 1 - a1, max(0, b1 - 1):b1 + 2] = (255, 0, 0)
        Image.fromarray(im).save(os.path.join(a.tagdir, name))
    json.dump(res, open(os.path.join(a.tagdir, "measure4d.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
