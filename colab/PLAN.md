# Colab street-depth plan (v2 for audit, 2026-12-04)

> **Status: run on 2026-12-04.** What actually ran differs from §2–§3 (T4 not A100, Mask2Former not SAM 3, own IoU tracker not ByteTrack). See **§10** for the real setup and results; §1–§9 are kept as the audited plan.

Goal: one short clip of the real Narges stretch, with numbers on it that satellite imagery cannot give.
Each number comes with an error bar we measured ourselves, never a bare "AI says".
Nothing runs until this plan is signed off.

v2 changes from v1: older models replaced, and a stronger GPU assumed (credits available).
- Depth Anything V2 Metric Outdoor is replaced by **Depth Pro 2-L + MoGe-2**.
- YOLOv8m is replaced by **RF-DETR Large**.
- SegFormer is replaced by **SAM 3** text prompts.
- The car-width focal hack is now a **check**, not the calibration.

## 1. Inputs

| Role | Clip (`data/raw/footage/cuts/`) | Why |
|---|---|---|
| Main | `F_arterial_eastbound_2026-09_0840-0910.mp4` (1080p30, 30 s; 0:00–0:20 used) | Most recent (2026-09), steady, no captions. Narges station in frame at 0:11–0:21, pedestrian at the median at ~0:03 |
| Backup main | `B_arterial_eastbound_station_0250-0310.mp4` (from 4K, 20 s) | Same stretch, sharper, 2026-11. Use if F fails the checks in §5 |
| Pedestrians | `H_aziz_masry_pedestrians_in_road_0005-0030.mp4` (720p, 25 s) | People walking in the carriageway between parked cars |
| Optional | `G_badawy_residential_drive_full.mp4` (720p) | Residential parked cars. Crop the dashboard strip at the bottom first |

The cab view (D) and the drone (E) are not used: D has wipers in frame, and aerial footage is outside what the depth models are built for.

## 2. Models

| Step | Model | Why this one | Licence (check every card before the run) |
|---|---|---|---|
| Depth, main | **Depth Pro 2-L** (`apple/DepthPro2-L`) + **`apple/DepthPro2-focal`** | Built for video: metric depth that stays consistent across frames, and it estimates the focal length itself, so it handles our unknown YouTube phone camera. Its authors rank it first on video tests with predicted focal length (self-reported) | Apple ML Research Model licence, **research/academic only**. Weights out ~2026-11-19, so the code is new |
| Depth, second opinion | **MoGe-2 ViT-L** (`moge-2-vitl-normal`) | Single image → metric 3D point map plus camera intrinsics. Mature (NeurIPS 2025). An independent model to cross-check Depth Pro 2 | MIT code; weights licence to confirm on the card |
| Objects | **RF-DETR Large** (`rfdetr`) + ByteTrack (`supervision`) | More accurate than YOLOv8m (COCO ≈50 mAP), and Large is still covered by Apache. The XL/2XL tiers are under a different licence (PML 1.0), so they're excluded | Apache 2.0 |
| Road / sidewalk / curb masks, open-vocabulary objects | **SAM 3** (`facebookresearch/sam3`), text prompts `road`, `sidewalk`, `curb`, `median`, `person`, `e-scooter`, `bollard` | Segments and tracks every match through the video from a short phrase. Covers e-scooters (absent from COCO) and gives the masks the measurements need | Meta "SAM License" (custom; read before use) |
| Fallback masks | SegFormer-B2 Cityscapes | Only if SAM 3's `sidewalk` / `road` masks are poor on the test frames | NVIDIA research licence |

Dropped:
- Depth Anything V2 Metric Outdoor: it assumes a KITTI-like camera and can't estimate the focal length.
- Depth Anything 3 Metric: it needs the focal length as input. That makes it a possible third opinion, not a main model.
- YOLOv8 / YOLO26: AGPL and no better than RF-DETR.

All the depth models are research or non-commercial. They're fine for the hackathon video, but the business slide must not imply WASL ships them.

## 3. Compute

- **GPU:** one A100 40 GB (or an L4 24 GB) on the user's credits (Colab Pro compute units, or Modal via `deploy` + `spawn`, never a detached run from a Claude shell).
- **Why it's needed:** Depth Pro 2-L at full 1080p, MoGe-2 ViT-L and SAM 3 video tracking won't all fit or run in time on a free T4.
- **Estimated GPU time:** 45–60 min for all clips at 10 fps, about 1 A100-hour.
- **Colab specifics:** pin the `2026.07` image (Python 3.12) and probe the environment before installing anything.
- **Test first:** a 10-frame smoke test of each model before the full run, because Depth Pro 2's code is two weeks old.

## 4. Pipeline

1. **Frames.** Decode at 10 fps (200 frames for 20 s), full resolution.
2. **Depth Pro 2.** Run it in video mode on the whole clip, with its focal estimator giving `f`. This is the main depth. On screen we say "depth over time", not "4D".
3. **MoGe-2.** Run it on every 5th frame. It gives its own metric point map and intrinsics, which feed the checks in §6.
4. **SAM 3.** Get road, sidewalk, curb and median masks plus tracked people, scooters and bollards. Run RF-DETR + ByteTrack in parallel for the standard classes (person, bicycle, car, motorcycle, bus, truck). Where the two disagree, look at it by eye.
5. **Point cloud and ground plane.** Back-project road pixels with Depth Pro 2's depth and `f`, then fit the ground plane with RANSAC, smoothed over time.
6. **Measurements (only ones the clip can support):**

   | Measure | How | Expected scale |
   |---|---|---|
   | Carriageway width, curb to median | Span of road-mask points across the plane, 10–20 m ahead | 3–4 lanes, roughly 10–14 m per direction |
   | Lane width | Width ÷ painted lane count (counted by eye) | ≈ 3.5 m |
   | Distance from camera to station footbridge / viaduct pillars | Median depth in the SAM 3 / hand box | Narration only |
   | Curb / median height above the road plane | Curb/median mask points vs road plane | 0.15–0.30 m: **at or below the expected noise**, kept only if C4 passes |
   | Counts | Unique tracks: people, cars, buses, e-scooters; people whose foot point is on road pixels | Counts, not speeds |

7. **Pedestrians in the road (clip H).** A person counts as "in the carriageway" when the box's bottom-centre lands on the road mask, not the sidewalk mask, for at least 5 frames in a row. Every flagged track is checked by eye.

Parked vs moving: this is unreliable from a moving camera, so cars are reported as "curbside" (foot point within 2.5 m of the road edge) or "in traffic", never "parked".
Garage ramps: none of our clips shows one clearly, so **the ramp claim is dropped** unless a clip turns up.

## 5. Outputs (`colab/out/`; large files gitignored)

- **`F_depth_sbs.mp4`:** the original with tracked boxes and SAM 3 mask outlines on the left, and Turbo-coloured depth with a metres colour bar on the right. A credit line ("Footage: خروجة 5roga, YouTube") and a "Model estimate" tag are on screen the whole time.
- **`H_pedestrians_sbs.mp4`:** the same for clip H, with the in-road people highlighted.
- **3–4 annotated stills (PNG)** with the measurements drawn on: width arrow, lane arrow, ± range.
- **`street_measurements.json`:** one entry per measurement, `{name, value_m, low_m, high_m, method, model, clip, t_start, t_end, check_status}`.
- **`QA.md`:** every check result, including failures. It also lists the exact model versions and licences.

## 6. Checks before any number goes in the video

| # | Check | Pass rule | If it fails |
|---|---|---|---|
| C1 | **Satellite / OSM width.** The same carriageway at Narges station measured with the Google Earth ruler and on teammate 1's graph | Depth Pro 2 width within ±15% of the satellite width | Show the depth video only, with no numbers |
| C2 | **Lane width** | 3.0–4.0 m | Same as C1 |
| C3 | **Stability.** Std of the width over the 20 s while driving straight | < 10% of the mean | Report a range, or drop the measure |
| C4 | **Curb / median height**, over ≥50 frames | Std < half the mean, and mean 0.1–0.5 m | **Drop the height claim** (the likely outcome; noted in QA) |
| C5 | **Detections.** Eye check of every flagged pedestrian and scooter, plus 20 random car boxes | No false in-road flags left in the final cut | Remove false tracks by hand and say so in QA |
| C6 | **Focal sanity.** Car widths implied by Depth Pro 2's `f` and depth (median over cars < 25 m away) | 1.6–2.0 m | Doubt Depth Pro 2's focal. Try MoGe-2's intrinsics; if neither passes, drop the numbers |
| C7 | **Two-model agreement.** Depth Pro 2 vs MoGe-2 carriageway width and station distance on the same frames | Within 10% | Show both values as the range, or drop the measure |

Error bars on screen come from C1, C6 and C7, never from a model's own confidence.
One honest caveat: a 2026 independent benchmark found that even the best monocular models are around 12% off on average, so C1 is the real gate.

## 7. What we will and won't say

- **Will:** "Monocular depth estimate (Depth Pro 2, cross-checked with MoGe-2 and satellite): carriageway ≈ X m (±Y)."
- **Won't:** centimetre-level curb heights, vehicle speeds, "parked on sidewalk", or garage ramps, unless a check supports them.
- **Won't call it 3D/4D reconstruction.** The Gaussian Splat stretch goal is **skipped**: no slow walking pan or orbit of a Narges corner exists in our footage, and the guide itself says dashcam clips fail COLMAP.

## 8. Time

About 2.5 h of wall time:

| Step | Time |
|---|---|
| Setup and the smoke test for each model | 30 min |
| Full GPU run | 45–60 min |
| Measurement code and checks | 45 min |
| Render the MP4s and stills | 20 min |

## 9. Decisions (audit, 2026-12-04)

- **Q1 Main clip: F.** The station sits mid-clip (0:11–0:21) with the pedestrian at the median at ~0:03; in B the station only enters at 0:17.5. **B is still run** as a replication: the same stretch on a different day and camera. Its carriageway width must agree with F's within 10% (check **C8**).
- **Q2 GPU:** Colab compute units, one A100 through the Colab CLI. Release the VM as soon as the run ends. *(A100/L4/G4 assignment returned 503 all day, colab-cli issue #273; Amro accepted a T4 at 720p.)*
- **Q3 Licence:** Depth Pro 2's research-only licence is accepted for the hackathon video.
- **Q4 Heights:** curb/median heights are dropped if C4 fails (left to me; this is the honest default).

## 10. What actually ran (2026-12-04)

### Setup
| Item | Planned | Actual |
|---|---|---|
| GPU | A100 40 GB | **Tesla T4 16 GB** (A100, L4 and G4 all returned 503; peak use 7.0 GiB) |
| Resolution | full 1080p | **1280×720**, fp16; depth clipped at 1000 m (sky) before the fp16 cast |
| Frames | 10 fps | 10 fps (every 3rd frame of 30 fps) |
| Depth, main | Depth Pro 2-L + focal head | as planned, `infer_video` on the whole clip; ~4.6 s/frame on the T4 |
| Depth, second | MoGe-2 ViT-L normal | as planned, every 5th saved frame (2 fps) |
| Masks | SAM 3 | **Mask2Former Swin-L, Mapillary Vistas** (SAM 3 is gated on HF; Vistas has curb, median and sidewalk classes) |
| Objects | RF-DETR L + ByteTrack | RF-DETR L (COCO, thr 0.35) + **own IoU tracker** (Hungarian, IoU ≥ 0.2, max age 3); `sv.ByteTrack` is gone from supervision 0.32 |
| Image | Colab 2026.07 / Py 3.12 | default runtime, Python 3.13, torch 2.14.1+cu130, transformers 5.24 |
| Code | — | `street_depth/vm_run.py` (GPU), `measure.py`, `qa.py`, `render.py`, `stills.py` (local CPU) |

Width method: back-project depth with the model's own focal, RANSAC road plane, lateral axis on the plane,
edges where boundary pixels (curb / barrier / median) outnumber drivable pixels in a slice 12–30 m ahead.

### Results (full table in `out/full/QA.md`)
- **F, beside Narges station (11–21 s):** Depth Pro 2 **16.6 m** (p10–p90 15.4–17.8, std 7%), MoGe-2 **18.0 m**;
  Google satellite **≥ 19.7 m** (lower bound, `street_depth/C1_satellite_reference.md`); **5 painted lanes**.
  - C1: Depth Pro 2 FAIL (−16%), MoGe-2 PASS (−9%). C2 PASS (3.3 / 3.6 / ≥ 3.9 m per lane). C3 PASS. C6 PASS (car 1.93 m).
    C6b camera 1.31 m. C7 PASS (8%). C4 FAIL (curb 0.06 m): height claim dropped.
  - The width gap between models is a scale gap: depth ratio 0.83 × focal ratio 0.90⁻¹ ≈ 0.92.
  - C5: 3 flagged tracks, all real = 2 people (one at the barrier nose 0.5–3.2 s; one standing in the road at the "النرجس" sign 18.2–19.9 s).
- **H, residential street (whole clip):** both models 11.8 m but Depth Pro 2 std 30% (C3 FAIL, no satellite) → width not shown.
  1 flagged in-road track (37, 5.2–18.1 s), checked by eye: a man standing in the middle of the road. C5 PASS.
- **B, same stretch, other camera (12–20 s; the station only enters at 17.5 s and 17.5–20 s alone is too noisy):**
  Depth Pro 2 **20.8 m**, MoGe-2 **23.6 m** (C7 FAIL, 13%); C3 FAIL (12%); C1 PASS for both; C2 FAIL (4.2 / 4.7 m per lane).
  Overlays checked by eye: the edges sit on the guideway-side curb and the separator curb, so this is a real reading.
  C5: the one flagged track (256) is a **false positive** (blue keep-right sign at the median nose); removed from video and counts.
- **C8 FAIL:** B vs F 22% (Depth Pro 2) and 27% (MoGe-2). The same road reads 16.6–23.6 m across two cameras and two models,
  so monocular depth here is good to about ±20%, not ±10%. Both models move together per camera (the scale comes from
  each model's focal estimate), so agreement between the two models (C7) is not independent evidence.
- **Fix: lane-line calibration (`street_depth/calib.py`, CPU only, same frames).** The painted lane spacing is the same
  length in both clips but reads 3.58 m in F and 4.13 m in B (Depth Pro 2): that is the per-camera scale error.
  Rescaling each clip to the common lane spacing gives **17.9 vs 19.4 m (8.4%): C8c PASS for Depth Pro 2**; MoGe-2
  19.5 vs 21.9 m (11.9%, B has only 9 MoGe frames): FAIL. C8c was added after C8 failed, so it is post hoc and labelled so in QA.
  Width in lanes (scale-free): F 4.66, B 4.91; F's left edge stops short of the inner lane under the station.
  Tried and dropped: automatic pillar spacing (masks merge or miss billboard-wrapped pillars); dash repeat length
  (too few dashes segmented); lane lines on the satellite (paint too faint at 0.11 m/px).
  Second satellite spot 150 m west of the station: guideway edge to separator **≈ 18.6 m** (scale from map coordinates).
- Cost: the whole run used **≈ 1.8 Colab compute units** (377.4 → 375.6); VM stopped right after the download.

### What goes on screen
- **"Carriageway ≈ 16–20 m · 5 lanes to cross"** (revised again after §11): clip F's depth from three methods
  (Depth Pro 2 16.6, MoGe-2 18.0, DA3 multi-frame fusion 15.6–16.5 m) gives the low end; the Google satellite
  (≥ 18.6 / ≥ 19.7 m) the high end. All three depth methods put the carriageway at 4.4–4.9 lane spacings.
  Never a raw single-clip depth number (raw C8 failed).
- The depth video is shown as a visual of the street (Turbo colour, "Model estimate" tag), not as the source of the number.
- Pedestrians in the carriageway, as eye-checked clips/stills, not counts. Vehicle/person totals are not shown (tracker ID switches inflate them).
- No curb heights, speeds, or "parked" claims.

## 11. 3D / 4D reconstruction (2026-12-04, night)

Goal: a smooth 3D model of the Narges stretch from the dashcam clip, and a multi-frame width measurement.

| Step | What ran | Result |
|---|---|---|
| GPU | Colab **L4** 24 GB (A100 still 503) | ≈ 4 CU; VM stopped after the run (balance 371.7) |
| Install | Depth Anything 3 (`--no-deps`, it pins python ≤ 3.13 / numpy < 2), gsplat 1.5.2 at DA3's pinned commit built with `-std=c++20` (torch 2.14 headers) | `street_depth/vm_setup4d.sh` |
| Poses + metric depth | **DA3NESTED-GIANT-LARGE-1.1** (CC BY-NC, research use), clip F 2–28 s at 3 fps = 78 views, 504 px | 19 s, 13.7 GB; drive = 317 m in 26 s (≈ 44 km/h); camera height 1.13 m (vs 1.31 Depth Pro 2: DA3's metric scale reads ~15–20 % small) |
| Feed-forward splat | DA3 Gaussian head, smoke test (7 s, 28 views) | `out4d/smoke_F/gs_video/…mp4`: clean near the drive line, moving van ghosts |
| Optimised splat | `gs_train.py`: gsplat, 7000 iters, 960×540, seeded from DA3 depth, cars/people/sky masked out of the loss (Mask2Former), DefaultStrategy densification | 210 s, 857 k Gaussians, masked PSNR 22.2 dB on the training views; `out4d/F_full/gs/splat.ply` (opens in SuperSplat) |
| 4D layer | per input frame, vehicles/people re-inserted from DA3 depth as time-stamped splats | moving traffic appears at the right time in the renders |
| Renders | slerp/lerp between the real camera poses, 8 in-betweens per pair (3 fps → 24 fps) | `renders/drive.mp4` smooth and clean; `renders/raised.mp4` (+1.5 m) shows floaters: a single forward pass does not support views far off the drive line |
| Bird's-eye measure | `measure4d.py`: all frames' labelled pixels fused onto the road plane, lateral offset relative to the camera track | clean sections 80–120 m / 120–160 m: width 16.5 / 15.6 m, lane spacing 3.5 / 3.55 m, **4.7 / 4.4 lane spacings** |

What it shows: the fused multi-frame reconstruction agrees with the single-frame models on clip F (≈ 16 m, ≈ 4.5 lane
spacings). Every monocular method needs an outside scale reference; the satellite stays the absolute anchor.
Tried and failed first: look-at camera path (drifts off the training views → smeared renders); a 7 m-high "drone" pass
(floaters). Not done: dynamic-object optimisation (true 4DGS of the cars); clip B reconstruction; station-length scale check.

### 11b. v2 / v3: splat + depth + AI repair (2026-12-05, early morning)

v1 looked bad off the drive line, so v2/v3 combine three things: Gaussian splatting (gsplat), DA3 metric depth as a
training signal, and **Difix** (`nvidia/difix_ref`, NVIDIA Difix3D+ CVPR 2025, one-step diffusion that cleans splat
renders using the nearest real frame as reference; own Py 3.11 venv because it pins diffusers 0.25).

| | v1 | v2 (`gs_train_v2.py`) | v3 (`gs_train_v3.py`) |
|---|---|---|---|
| views | 78 (3 fps) | 130 (5 fps), every 8th held out (16 test) | same |
| depth loss | none | rendered depth vs DA3, relative L1, λ 0.3 → 0.1 | same |
| sky | flat colour | alpha penalty + sky gradient fitted on sky pixels | + skyline seam band ignored, penalty ×2 |
| cars | all masked, re-inserted per frame | all masked, static scene only | **parked cars kept**: vehicle pixels whose DA3 depth re-projects into views i±2, i±4 within 20 % (parked 5–12 % error, moving 30–160 %) |
| regularisers | – | opacity, anisotropy, per-image colour affine, near-camera prune | + Gaussian size ≤ 12 % of distance to the nearest camera |
| Difix in training | – | 2 rounds (it 6000, 9500): render shifted/raised views, Difix, add as pseudo ground truth (266 views) | same, clip ends skipped (Difix invented a monorail there) |
| result | 857 k G, train-view PSNR 22.2 | 341 k G, train 18.7, held-out 16.8 dB | 525 k G, train 19.5, held-out 16.8 dB |

Held-out PSNR did not move (16.9 → 16.5 → 16.8 across the Difix rounds); the visible gain is off the drive line
(raised/high views: no sky smears, coherent road, parked cars). Difix on the final frames gives near-photoreal stills
(`out4d/v3/sheet_*.png`), but it also re-paints traffic from the reference frame, so label it "AI-enhanced".
Difix runs ≈ 1.4–2 s per frame on the L4; whole-video post-pass only for `raised` and `high` (21 min each).
Flicker check: mean frame-to-frame change raw vs Difix = 9.1 vs 9.4 (raised), 11.3 vs 11.0 (high), so no added
flicker. Side-by-side: `out4d/v3/raised_raw_vs_difix.mp4`. Best clip for the video: `raised_difix.mp4`.
Outputs: `out4d/v2/`, `out4d/v3/F_v2/gs3/` (renders, stills, splat.ply 130 MB).

### 11c. v4 / v5: car removal + depth QA (2026-12-05, morning)

- **v4 (every vehicle removed).** ProPainter on 10-fps 960×544 frames with every vehicle/person masked, each vehicle mask
  extended down over its shadow (`inpaint_prep.py --shadow 0.3`; without it dark puddles stay on the road). DA3 again on
  the car-free frames, splat `gs_train_v4.py` (inpainted pixels weighted 0.35). Held-out PSNR 17.56 dB (v3 16.79 dB,
  but v4 is scored against inpainted targets, so the gap overstates it). Road is clean; **the parked rows on the right
  curb become a brown smear** (no frame ever shows the curb behind them). Outputs `out4d/v4/`, side-by-side
  `out4d/v4/cmp_v3_v4_065.jpg`. The first VM was lost with this run on it; `street_depth/rerun_all.sh` + local
  `dl_loop.sh` reran it with download-as-you-go.
- **v5 (moving traffic only).** `street_depth/moving_masks.py` decides moving vs parked on the raw-frame DA3 run (a
  vehicle pixel is parked when its depth re-projects onto vehicle pixels at the same depth in views i±2, i±4, 20 %):
  17 % of vehicle pixels are parked, check sheet `out4d/v5_moving_sheet.jpg`. `inpaint_prep.py --moving` removes a
  vehicle blob whole when ≥ 50 % of it is moving; `gs_train_v4.py --inp-masks` down-weights only what ProPainter filled.
  Chain `street_depth/rerun_v5.sh`, outputs `out4d/v5/`.
- **Depth QA** (`street_depth/depth_qa.py`, no ground truth needed; F clip, 130 views):

  | | DA3 raw frames | DA3 car-free | depth rendered from the v4 splat |
  |---|---:|---:|---:|
  | same point, views 2 apart, within 10 % | 0.747 | 0.771 | **0.841** |
  | same point, views 4 apart, within 10 % | 0.651 | 0.699 | **0.733** |
  | camera height robust CV (should be ~0) | 0.259 | 0.241 | **0.214** |
  | camera path | 345 m (1st run) | 306.5 m | 306.5 m |

  DA3 on the car-free frames reproduces across two VMs (306.3 vs 306.5 m). Scale still wobbles (camera height
  0.8–1.6 m p10–p90). **Station-length scale check: not possible with our clips.** F ends under the station; B
  (`depth_qa_B_v1.json`) only reaches the station in its last frames, and DA3's B track has a 273 m pose jump at frame
  71 (a chunk seam), now caught by a pose-jump guard in `depth_qa.py`. On-screen claim stays "carriageway ≈ 16–20 m".
- **Concept edits.** Fireworks no longer serves FLUX Kontext serverless, so Qwen-Image-Edit-2509 runs on Colab in NF4.
  First run: pure noise, because NF4 on every layer breaks it. Rerun keeps img_in/txt_in/norm_out/proj_out/
  time_text_embed and block 0's modulation in bf16 (`street_depth/qwen_edit.py`).
