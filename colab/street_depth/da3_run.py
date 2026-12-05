"""Colab VM: Depth Anything 3 on a stretch of a clip -> metric poses, depth, point cloud, feed-forward 3D Gaussians.

usage: python da3_run.py --clip F --t0 5 --t1 25 --fps 4 --res 504 --tag F_station [--model depth-anything/DA3NESTED-GIANT-LARGE-1.1]
writes /content/out4d/<tag>/: frames/, npz (depth, conf, exts w2c, ixts, image), glb, gs_ply, gs_video, run.json
"""
import argparse, glob, json, os, subprocess, time
import numpy as np
import torch

CLIPS = {"F": "F_arterial_eastbound_2026-09_0840-0910.mp4", "B": "B_arterial_eastbound_station_0250-0310.mp4"}

ap = argparse.ArgumentParser()
ap.add_argument("--clip", default="F")
ap.add_argument("--t0", type=float, default=5.0)
ap.add_argument("--t1", type=float, default=25.0)
ap.add_argument("--fps", type=float, default=4.0)
ap.add_argument("--res", type=int, default=504)
ap.add_argument("--tag", default=None)
ap.add_argument("--model", default="depth-anything/DA3NESTED-GIANT-LARGE-1.1")
ap.add_argument("--export", default="npz-glb-gs_ply-gs_video")
ap.add_argument("--no-gs", action="store_true")
ap.add_argument("--frames-dir", default=None, help="use these (e.g. car-free inpainted) frames instead of the clip; taken every --stride-th, src index from --src-fps")
ap.add_argument("--stride", type=int, default=1)
ap.add_argument("--src-fps", type=float, default=10.0)
a = ap.parse_args()
tag = a.tag or f"{a.clip}_{a.t0:g}-{a.t1:g}_{a.fps:g}fps"
out = f"/content/out4d/{tag}"
fdir = f"{out}/frames"
os.makedirs(fdir, exist_ok=True)
t = time.time()
# frames: exact timestamps t0, t0+1/fps, ... ; file name carries the source frame index at 30 fps
for old in glob.glob(f"{fdir}/*.jpg"):
    os.remove(old)
if a.frames_dir:
    from PIL import Image as _I
    src_files = sorted(glob.glob(f"{a.frames_dir}/*.png")) + sorted(glob.glob(f"{a.frames_dir}/*.jpg"))
    for k, f in enumerate(src_files[::a.stride]):
        _I.open(f).convert("RGB").save(f"{fdir}/{k + 1:05d}.jpg", quality=95)
    a.fps = a.src_fps / a.stride
else:
    subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(a.t0), "-t", str(a.t1 - a.t0), "-i", f"/content/clips/{CLIPS[a.clip]}",
                    "-vf", f"fps={a.fps}", "-q:v", "2", f"{fdir}/%05d.jpg"], check=True)
imgs = sorted(glob.glob(f"{fdir}/*.jpg"))
src_idx = [int(round((a.t0 + k / a.fps) * 30)) for k in range(len(imgs))]
print(f"{len(imgs)} frames t={a.t0}-{a.t1}s @{a.fps}fps", flush=True)

from depth_anything_3.api import DepthAnything3
model = DepthAnything3.from_pretrained(a.model).to("cuda").eval()
print("model loaded", round(time.time() - t), "s", flush=True)
torch.cuda.reset_peak_memory_stats()
t1 = time.time()
with torch.inference_mode():
    pred = model.inference(image=imgs, process_res=a.res, ref_view_strategy="middle", infer_gs=not a.no_gs,
                           export_dir=out, export_format=a.export if not a.no_gs else "npz-glb",
                           export_kwargs={"gs_video": {"trj_mode": "interpolate_smooth", "video_quality": "high"}})
dt = time.time() - t1
ext = pred.extrinsics  # (N,3,4) w2c
c2w_t = []
for E in ext:
    R, tt = E[:, :3], E[:, 3]
    c2w_t.append(-R.T @ tt)
c2w_t = np.array(c2w_t)
step = np.linalg.norm(np.diff(c2w_t, axis=0), axis=1)
info = {"clip": CLIPS[a.clip], "t0": a.t0, "t1": a.t1, "fps": a.fps, "n": len(imgs), "src_frame_idx_30fps": src_idx,
        "model": a.model, "process_res": a.res, "depth_hw": list(pred.depth.shape[1:]), "seconds": round(dt, 1),
        "peak_gib": round(torch.cuda.max_memory_allocated() / 2**30, 2), "gpu": torch.cuda.get_device_name(0),
        "fx_median": float(np.median(pred.intrinsics[:, 0, 0])), "path_length_m": float(step.sum()),
        "step_m_median": float(np.median(step)), "depth_median": float(np.median(pred.depth))}
np.savez_compressed(f"{out}/da3_pred.npz", depth=pred.depth.astype(np.float16), conf=pred.conf.astype(np.float16),
                    exts=ext.astype(np.float32), ixts=pred.intrinsics.astype(np.float32),
                    image=pred.processed_images, src_idx=np.array(src_idx))
json.dump(info, open(f"{out}/run.json", "w"), indent=1)
print("DA3 DONE", json.dumps(info), flush=True)
print(subprocess.run(f"ls -la {out}", shell=True, capture_output=True, text=True).stdout)
