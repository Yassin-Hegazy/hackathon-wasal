"""WASL street-depth GPU pass (runs on a Colab A100). See colab/PLAN.md.

For each clip, it writes into OUT/<clip>/:
  depthpro2.npz  depth (T, h, w) float16 in metres at SAVE_W width, frame_idx, f_px (full-res pixels)
  moge2.npz      depth (K, h, w) float16, fx_px/fy_px/cx_px/cy_px (full-res pixels), frame_idx
  seg.npz        labels (T, h, w) uint8 (Mapillary Vistas ids), id2label JSON, frame_idx
  det.npz        per-detection rows: frame_idx, x1,y1,x2,y2 (full-res px), conf, class_id, tracker_id
  meta.json      timings, versions, shapes, model ids

Frames: every STEP-th decoded frame (30 fps / 3 = 10 fps). Depth Pro 2 sees ALL frames
(its temporal model wants the native rate); only every STEP-th result is saved.

usage: python vm_run.py --clips F,B,H [--max-frames N] [--models dp2,moge,seg,det]
"""
import argparse, json, os, time, inspect, sys
import numpy as np
import torch

CLIPS = {
    "F": "F_arterial_eastbound_2026-09_0840-0910.mp4",
    "B": "B_arterial_eastbound_station_0250-0310.mp4",
    "H": "H_aziz_masry_pedestrians_in_road_0005-0030.mp4",
}
IN = "/content/clips"
OUT = "/content/out"
STEP = 3
SAVE_W = {"F": 960, "B": 960, "H": 640}  # saved depth/seg width (frames may be 1280 wide)
COCO_KEEP = {"person", "bicycle", "car", "motorcycle", "bus", "truck"}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


MAX_W = 1920  # set by --max-w; frames wider than this are downscaled (T4: 1280 -> 720p)
DTYPE = torch.bfloat16  # set by --precision; T4 (Turing) has no bf16, use fp16


def decode_rgb(path, max_frames=None):
    import av, cv2
    from depth_pro_2 import upright
    frames = []
    with av.open(path) as c:
        for i, f in enumerate(c.decode(video=0)):
            if max_frames and i >= max_frames:
                break
            a = np.asarray(upright(f))  # RGB uint8 (H, W, 3)
            if a.shape[1] > MAX_W:
                a = resize(a, MAX_W, cv2.INTER_AREA)
            frames.append(np.ascontiguousarray(a))
    return frames


def resize(a, w, interp):
    import cv2
    h = round(a.shape[0] * w / a.shape[1])
    return cv2.resize(a, (w, h), interpolation=interp)


def run_dp2(clip, frames, odir, meta):
    import cv2
    from functools import partial
    from huggingface_hub import hf_hub_download
    from safetensors.torch import load_file
    from depth_pro_2 import DepthPro2
    from depth_pro_2.model import to_normalized_tensor
    from depth_pro_2.network.fov import FOVEstimator

    t0 = time.time()
    model = DepthPro2.from_pretrained("apple/DepthPro2-L", precision=DTYPE)
    model.fov = FOVEstimator(DTYPE)
    model.fov.load_state_dict(load_file(hf_hub_download("apple/DepthPro2-focal", "model.safetensors")))
    model = model.to("cuda").eval()
    tf = partial(to_normalized_tensor, device=torch.device("cuda"))

    # Focal: our own record of what the estimator says (median over the first 16 frames),
    # passed explicitly to infer_video when it accepts f_px, so we know exactly what was used.
    with torch.no_grad(), torch.autocast("cuda", dtype=DTYPE):
        stack = torch.stack([tf(f) for f in frames[:16]])
        f_each = model.fov.focal_length_px(stack)
    f_each = np.atleast_1d(f_each.float().cpu().numpy() if torch.is_tensor(f_each) else np.asarray(f_each, float))
    f_px = float(np.median(f_each))
    sig = inspect.signature(model.infer_video)
    kw = {"f_px": f_px} if "f_px" in sig.parameters else {}
    meta["dp2"] = {"model": "apple/DepthPro2-L + apple/DepthPro2-focal", "precision": str(DTYPE),
                   "f_px_first16": f_each.tolist(), "f_px": f_px,
                   "f_px_passed": bool(kw), "infer_video_sig": str(sig)}
    log(clip, "dp2 f_px", round(f_px, 1), "passed" if kw else "not passed (model uses its own median)")

    keep, idx, first_keys = [], [], None
    with torch.no_grad():
        for i, pred in enumerate(model.infer_video((tf(f) for f in frames), **kw)):
            if first_keys is None:
                first_keys = sorted(pred.keys())
            if i == 0 and "focallength_px" in pred:
                fp = pred["focallength_px"]
                meta["dp2"]["focallength_px_model"] = float(fp.float().mean()) if torch.is_tensor(fp) else float(fp)
            if i % STEP == 0:
                d = pred["depth"].float().cpu().numpy()
                d = np.where(np.isfinite(d), np.clip(d, 0, 1000.0), 0.0)  # sky -> capped, fp16-safe
                keep.append(resize(d, SAVE_W[clip], cv2.INTER_AREA).astype(np.float16))
                idx.append(i)
    meta["dp2"].update(pred_keys=first_keys, seconds=round(time.time() - t0, 1),
                       n_frames=len(frames), full_hw=list(frames[0].shape[:2]))
    np.savez_compressed(f"{odir}/depthpro2.npz", depth=np.stack(keep), frame_idx=np.array(idx), f_px=f_px)
    log(clip, "dp2 done", len(keep), "saved,", meta["dp2"]["seconds"], "s, keys", first_keys)
    del model
    torch.cuda.empty_cache()


def run_moge(clip, frames, odir, meta, every=5):
    import cv2
    from moge.model.v2 import MoGeModel
    t0 = time.time()
    model = MoGeModel.from_pretrained("Ruicheng/moge-2-vitl-normal").cuda().eval()
    H, W = frames[0].shape[:2]
    D, K, idx = [], [], []
    with torch.no_grad():
        for i in range(0, len(frames), STEP * every):
            x = torch.tensor(frames[i] / 255.0, dtype=torch.float32, device="cuda").permute(2, 0, 1)
            o = model.infer(x)
            d = o["depth"].float().cpu().numpy()
            m = o["mask"].cpu().numpy().astype(bool) if "mask" in o else np.isfinite(d)
            d = np.where(m & np.isfinite(d), d, 0.0)
            D.append(resize(d, SAVE_W[clip], cv2.INTER_AREA).astype(np.float16))
            k = o["intrinsics"].float().cpu().numpy()  # normalised (fx/W, fy/H, cx/W, cy/H)
            K.append([k[0, 0] * W, k[1, 1] * H, k[0, 2] * W, k[1, 2] * H])
            idx.append(i)
    K = np.array(K)
    np.savez_compressed(f"{odir}/moge2.npz", depth=np.stack(D), frame_idx=np.array(idx),
                        fx_px=K[:, 0], fy_px=K[:, 1], cx_px=K[:, 2], cy_px=K[:, 3])
    meta["moge"] = {"model": "Ruicheng/moge-2-vitl-normal", "seconds": round(time.time() - t0, 1),
                    "n": len(idx), "fx_px_median": float(np.median(K[:, 0])), "keys": sorted(o.keys())}
    log(clip, "moge done", meta["moge"])
    del model
    torch.cuda.empty_cache()


def run_seg(clip, frames, odir, meta):
    import cv2
    from PIL import Image
    from transformers import AutoImageProcessor, Mask2FormerForUniversalSegmentation
    name = "facebook/mask2former-swin-large-mapillary-vistas-semantic"
    t0 = time.time()
    proc = AutoImageProcessor.from_pretrained(name)
    model = Mask2FormerForUniversalSegmentation.from_pretrained(name).cuda().eval()
    L, idx = [], []
    with torch.no_grad():
        for i in range(0, len(frames), STEP):
            img = Image.fromarray(frames[i])
            inp = proc(images=img, return_tensors="pt").to("cuda")
            out = model(**inp)
            lab = proc.post_process_semantic_segmentation(out, target_sizes=[img.size[::-1]])[0]
            lab = lab.cpu().numpy().astype(np.uint8)
            L.append(resize(lab, SAVE_W[clip], cv2.INTER_NEAREST))
            idx.append(i)
    id2label = {int(k): v for k, v in model.config.id2label.items()}
    np.savez_compressed(f"{odir}/seg.npz", labels=np.stack(L), frame_idx=np.array(idx),
                        id2label=json.dumps(id2label))
    meta["seg"] = {"model": name, "seconds": round(time.time() - t0, 1), "n": len(idx)}
    log(clip, "seg done", meta["seg"])
    del model
    torch.cuda.empty_cache()


class IouTracker:
    """Minimal per-class IoU tracker (Hungarian matching). Replaces sv.ByteTrack, removed in supervision 0.32."""

    def __init__(self, iou_min=0.2, max_age=3):
        self.iou_min, self.max_age, self.next_id, self.tracks = iou_min, max_age, 1, {}

    @staticmethod
    def iou(a, b):
        x1 = np.maximum(a[:, None, 0], b[None, :, 0]); y1 = np.maximum(a[:, None, 1], b[None, :, 1])
        x2 = np.minimum(a[:, None, 2], b[None, :, 2]); y2 = np.minimum(a[:, None, 3], b[None, :, 3])
        inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
        aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]); bb = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
        return inter / (aa[:, None] + bb[None, :] - inter + 1e-9)

    def update(self, boxes, classes):
        from scipy.optimize import linear_sum_assignment
        ids = np.zeros(len(boxes), dtype=int)
        for t in self.tracks.values():
            t["age"] += 1
        for c in set(classes.tolist()):
            di = np.where(classes == c)[0]
            tk = [k for k, t in self.tracks.items() if t["cls"] == c]
            if tk:
                M = self.iou(boxes[di], np.array([self.tracks[k]["box"] for k in tk]))
                r, q = linear_sum_assignment(-M)
                for i, j in zip(r, q):
                    if M[i, j] >= self.iou_min:
                        ids[di[i]] = tk[j]
            for i in di:
                if ids[i] == 0:
                    ids[i] = self.next_id
                    self.next_id += 1
                self.tracks[ids[i]] = {"box": boxes[i], "cls": c, "age": 0}
        self.tracks = {k: t for k, t in self.tracks.items() if t["age"] <= self.max_age}
        return ids


def run_det(clip, frames, odir, meta):
    from PIL import Image
    from rfdetr import RFDETRLarge
    try:
        from rfdetr.assets.coco_classes import COCO_CLASSES
    except ImportError:
        from rfdetr.util.coco_classes import COCO_CLASSES
    t0 = time.time()
    model = RFDETRLarge()
    tracker = IouTracker()
    rows = []
    for i in range(0, len(frames), STEP):
        det = model.predict(Image.fromarray(frames[i]), threshold=0.35)
        names = [COCO_CLASSES[c] for c in det.class_id]
        det = det[np.array([n in COCO_KEEP for n in names], dtype=bool)]
        tids = tracker.update(det.xyxy, det.class_id) if len(det) else []
        for b, c, k, t in zip(det.xyxy, det.confidence, det.class_id, tids):
            rows.append([i, *b.tolist(), float(c), int(k), int(t)])
    rows = np.array(rows, dtype=np.float32).reshape(-1, 8)
    np.savez_compressed(f"{odir}/det.npz", rows=rows,
                        columns=np.array(["frame_idx", "x1", "y1", "x2", "y2", "conf", "class_id", "tracker_id"]),
                        class_names=json.dumps({int(k): v for k, v in COCO_CLASSES.items()}))
    meta["det"] = {"model": "rfdetr RFDETRLarge (COCO), threshold 0.35, IoU tracker @10fps (iou>=0.2, max_age 3)",
                   "seconds": round(time.time() - t0, 1), "rows": int(len(rows)),
                   "tracks": int(len(set(rows[:, 7].tolist()))) if len(rows) else 0}
    log(clip, "det done", meta["det"])
    del model
    torch.cuda.empty_cache()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips", default="F,B,H")
    ap.add_argument("--max-frames", type=int, default=None)
    ap.add_argument("--models", default="dp2,moge,seg,det")
    ap.add_argument("--tag", default="full")
    ap.add_argument("--max-w", type=int, default=1920)
    ap.add_argument("--precision", default="bf16", choices=["bf16", "fp16", "fp32"])
    a = ap.parse_args()
    global MAX_W, DTYPE
    MAX_W = a.max_w
    DTYPE = {"bf16": torch.bfloat16, "fp16": torch.float16, "fp32": torch.float32}[a.precision]
    models = a.models.split(",")
    for clip in a.clips.split(","):
        odir = f"{OUT}/{a.tag}/{clip}"
        os.makedirs(odir, exist_ok=True)
        frames = decode_rgb(f"{IN}/{CLIPS[clip]}", a.max_frames)
        meta = {"clip": CLIPS[clip], "n_decoded": len(frames), "full_hw": list(frames[0].shape[:2]),
                "step": STEP, "save_w": SAVE_W[clip], "torch": torch.__version__,
                "gpu": torch.cuda.get_device_name(0), "python": sys.version.split()[0]}
        log(clip, "decoded", len(frames), "frames", frames[0].shape)
        for m, fn in (("dp2", run_dp2), ("moge", run_moge), ("seg", run_seg), ("det", run_det)):
            if m not in models:
                continue
            try:
                fn(clip, frames, odir, meta)
            except Exception as e:  # keep going; the failure is recorded in meta.json
                import traceback
                meta[m + "_error"] = traceback.format_exc()
                log(clip, m, "FAILED", repr(e))
            torch.cuda.empty_cache()
            json.dump(meta, open(f"{odir}/meta.json", "w"), indent=1)
        log(clip, "peak GPU GiB", round(torch.cuda.max_memory_reserved() / 2**30, 1))
    log("ALL DONE")


if __name__ == "__main__":
    main()
