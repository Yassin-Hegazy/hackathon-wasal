"""Side-by-side videos: original + tracked boxes | Depth Pro 2 metric depth (Turbo, metres).

usage: python render.py OUTDIR CLIPS_DIR [--clips F,B,H] [--dmax 60]
Writes OUTDIR/<clip>_depth_sbs.mp4 (1920x540, 30 fps, every 10 fps result shown for 3 frames).
"""
import argparse, json, os, subprocess
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

CLIPS = {
    "F": ("F_arterial_eastbound_2026-09_0840-0910.mp4", "Footage: 5roga (Khrouga), YouTube, 2026-09"),
    "B": ("B_arterial_eastbound_station_0250-0310.mp4", "Footage: Explore with Sami, YouTube, 2026-11"),
    "H": ("H_aziz_masry_pedestrians_in_road_0005-0030.mp4", "Footage: Gawla, YouTube, 2024-03"),
}
COLORS = {"car": (80, 160, 255), "bus": (255, 160, 40), "truck": (255, 160, 40),
          "motorcycle": (180, 255, 120), "bicycle": (180, 255, 120), "person": (255, 230, 60)}
FONT = None
for p in ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
          "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
    if os.path.exists(p):
        FONT = p
        break


def font(sz):
    return ImageFont.truetype(FONT, sz) if FONT else ImageFont.load_default()


def turbo(d, dmax):
    x = np.clip(d.astype(np.float32) / dmax, 0, 1)
    x = (255 * (1 - x)).astype(np.uint8)  # near = warm, far = cool
    rgb = cv2.applyColorMap(x, cv2.COLORMAP_TURBO)[..., ::-1]
    rgb[d <= 0] = 0
    return rgb


def colorbar(h, dmax, w=70):
    bar = np.zeros((h, w, 3), np.uint8)
    ramp = np.linspace(dmax, 0, h - 40)[:, None].repeat(18, 1)
    bar[20:h - 20, 8:26] = turbo(ramp, dmax)
    im = Image.fromarray(bar)
    dr = ImageDraw.Draw(im)
    for m in range(0, int(dmax) + 1, 10):
        y = 20 + (h - 40) * (1 - m / dmax)
        dr.line([(26, y), (32, y)], fill=(255, 255, 255))
        dr.text((34, y - 8), f"{m} m", fill=(255, 255, 255), font=font(13))
    return np.asarray(im)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("clipsdir")
    ap.add_argument("--clips", default="F,B,H")
    ap.add_argument("--dmax", type=float, default=60)
    a = ap.parse_args()
    raw = json.load(open(os.path.join(a.outdir, "street_measurements_raw.json")))
    for clip in a.clips.split(","):
        od = os.path.join(a.outdir, clip)
        if not os.path.exists(os.path.join(od, "depthpro2.npz")):
            continue
        dp2 = np.load(os.path.join(od, "depthpro2.npz"))
        det = np.load(os.path.join(od, "det.npz"))
        names = json.loads(str(det["class_names"]))
        qa_path = os.path.join(a.outdir, "street_measurements.json")
        false = {t for e in (json.load(open(qa_path, encoding="utf-8")) if os.path.exists(qa_path) else [])
                 if e.get("clip") == clip for t in e.get("false_positive_tracks", [])}
        rows = det["rows"]
        rows = rows[~np.isin(rows[:, 7], list(false))] if false else rows  # eye-checked false positives (QA C5) are not drawn
        flagged = {f["tracker_id"]: set(f["frames"]) for f in raw.get(clip, {}).get("ped_in_road", []) if f["tracker_id"] not in false}
        D, idx = dp2["depth"], dp2["frame_idx"]
        h, w = D.shape[1:]
        cap = cv2.VideoCapture(os.path.join(a.clipsdir, CLIPS[clip][0]))
        meta = json.load(open(os.path.join(od, "meta.json")))
        s = w / meta["full_hw"][1]  # boxes are in the (possibly downscaled) frames the models saw
        cb = colorbar(h, a.dmax)
        tmp = os.path.join(a.outdir, f"{clip}_sbs_tmp.mp4")
        out_path = os.path.join(a.outdir, f"{clip}_depth_sbs.mp4")
        vw = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"mp4v"), 30, (w * 2 + cb.shape[1], h))
        k, fi = 0, 0
        while k < len(idx):
            ok, frame = cap.read()
            if not ok:
                break
            if fi == idx[k]:
                left = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)[..., ::-1].copy()
                im = Image.fromarray(left)
                dr = ImageDraw.Draw(im)
                for r in rows[rows[:, 0] == fi]:
                    _, x1, y1, x2, y2, conf, cid, tid = r
                    nm = names.get(str(int(cid)), "?")
                    inroad = nm == "person" and int(tid) in flagged and fi in flagged[int(tid)]
                    col = (255, 50, 50) if inroad else COLORS.get(nm, (220, 220, 220))
                    dr.rectangle([x1 * s, y1 * s, x2 * s, y2 * s], outline=col, width=3 if inroad else 2)
                    if inroad:
                        dr.text((x1 * s, y1 * s - 16), "in road", fill=col, font=font(14))
                dr.rectangle([0, h - 26, w, h], fill=(0, 0, 0))
                dr.text((8, h - 23), CLIPS[clip][1], fill=(255, 255, 255), font=font(15))
                right = Image.fromarray(turbo(D[k], a.dmax))
                dr2 = ImageDraw.Draw(right)
                dr2.rectangle([0, h - 26, w, h], fill=(0, 0, 0))
                dr2.text((8, h - 23), "Model estimate: monocular depth (Depth Pro 2), metres",
                         fill=(255, 255, 255), font=font(15))
                panel = np.concatenate([np.asarray(im), np.asarray(right), cb], 1)
                bgr = panel[..., ::-1].copy()
            if fi >= idx[0]:
                vw.write(bgr)
            if fi == idx[k]:
                k += 1
            fi += 1
        vw.release()
        cap.release()
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, "-c:v", "libx264", "-crf", "18",
                        "-pix_fmt", "yuv420p", out_path], check=True)
        os.remove(tmp)
        print("wrote", out_path)


if __name__ == "__main__":
    main()
