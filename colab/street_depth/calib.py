"""Lane-line calibration of the carriageway width (fix for the C8 failure).

Per frame and per depth model: carriageway width (measure.width_series, edges 12-30 m ahead) and the spacing of the
painted lane lines (dashes.lines_and_periods, 5-30 m ahead), on the same depth map. Their ratio is the width in
lanes, which does not depend on the model's scale (both scale together). The painted lane spacing is the same
physical length in clips F and B, so calibrating each clip to a common lane spacing removes the per-camera scale error;
C8 is then rechecked on the calibrated widths.

usage: python calib.py OUTDIR [--win F:11:21,B:12:20] [--lanes 5]
"""
import argparse, json, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import measure as m
import dashes as dsh


def per_frame(outdir, clip, model, t0, t1):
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
    h, w = D.shape[1:]
    rows = []
    for k, i in enumerate(idx):
        t = int(i) / 30.0
        if not (t0 <= t <= t1) or int(i) not in pos:
            continue
        L = sg["labels"][pos[int(i)]]
        ws = m.width_series(D[k:k + 1], L[None], id2, f, w / 2, h / 2)
        width = ws[0, 1]
        _, gaps = dsh.lines_and_periods(D[k], L, id2, f)
        lane = float(np.median(gaps)) if gaps else np.nan
        rows.append((t, width, lane, len(gaps)))
    return np.array(rows).reshape(-1, 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--win", default="F:11:21,B:12:20")
    ap.add_argument("--models", default="dp2,moge")
    ap.add_argument("--lanes", type=int, default=5)
    a = ap.parse_args()
    wins = {w.split(":")[0]: (float(w.split(":")[1]), float(w.split(":")[2])) for w in a.win.split(",") if w}
    res = {}
    for model in a.models.split(","):
        for clip, (t0, t1) in wins.items():
            r = per_frame(a.outdir, clip, model, t0, t1)
            np.savetxt(os.path.join(a.outdir, f"calib_{clip}_{model}.csv"), r, delimiter=",", fmt="%.3f",
                       header="t_s,width_m,lane_spacing_m,n_lane_gaps")
            both = r[np.isfinite(r[:, 1]) & np.isfinite(r[:, 2])]
            res[f"{clip}_{model}"] = {
                "width_m": m.summarize(r[:, 1]), "lane_spacing_m": m.summarize(r[:, 2]),
                "width_in_lanes": m.summarize(both[:, 1] / both[:, 2]) if len(both) else None,
                "frames": int(len(r)), "frames_with_both": int(len(both))}
        # common lane spacing = mean of the two clips' medians; calibrated width = width * common / clip spacing
        sp = {c: res[f"{c}_{model}"]["lane_spacing_m"]["median"] for c in wins}
        common = float(np.mean(list(sp.values())))
        for c in wins:
            r = res[f"{c}_{model}"]
            r["scale_to_common"] = common / sp[c]
            r["width_calibrated_to_common_m"] = r["width_m"]["median"] * common / sp[c]
        cs = list(wins)
        a_, b_ = (res[f"{c}_{model}"]["width_calibrated_to_common_m"] for c in cs[:2])
        res[f"C8_calibrated_{model}"] = {"clips": cs[:2], "values_m": [a_, b_], "pct": abs(a_ - b_) / ((a_ + b_) / 2) * 100,
                                         "common_lane_spacing_m": common}
        for c in wins:
            r = res[f"{c}_{model}"]
            print(f"{c} {model}: width {r['width_m']['median']:.1f} m, lane spacing {r['lane_spacing_m']['median']:.2f} m, "
                  f"width in lanes {r['width_in_lanes']['median']:.2f} (n={r['width_in_lanes']['n']}), "
                  f"calibrated {r['width_calibrated_to_common_m']:.1f} m (x{r['scale_to_common']:.3f})")
        print(f"  C8 calibrated {model}: {a_:.1f} vs {b_:.1f} m = {res[f'C8_calibrated_{model}']['pct']:.1f}%")
    json.dump(res, open(os.path.join(a.outdir, "lane_calibration.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
