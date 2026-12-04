# WASL | وصل — Colab 3D/4D Street Vision & Architectural Redesign Guide

## 1. Street-Level Validation on Google Colab (Teammate 3)

Satellite imagery shows roof footprints and road widths, **but cannot see** steep residential garage ramps, curb heights, cars parked over sidewalks, shop encroachments, or Monorail pillar clearances.

### Recommended Primary Pipeline (20–30 min on Free Colab T4 — High Reliability)
**4D Spatio-Temporal Metric Depth / Heightmap + Obstruction Detection on YouTube Driving/Walking Clips**

1. **Input:** A clean 15–20 second clip from a credited **2025/2026 YouTube driving or walking tour** of **South Teseen / Narges (New Cairo)** (720p, 15–30 fps).
2. **Models on Colab T4:**
   - **Depth Anything V2 (Metric Outdoor Large)** → predicts per-pixel **metric distance & relative elevation/heightmap** across every video frame (detecting steep garage-ramp drops, curb height, median barrier height, and road crossing span).
   - **YOLOv8 (`yolov8m.pt`)** → detects cars parked on sidewalks, fast-moving arterial vehicles, pedestrians jaywalking, and micro-mobility riders.
3. **Output for Video:** Side-by-side split screen:
   - *Left:* Original credited South Teseen / Narges street clip with YOLOv8 bounding boxes (parked sidewalk cars + arterial traffic).
   - *Right:* Live metric depth/heightmap colorized in Inferno/Turbo showing continuous elevation/obstruction geometry frame-by-frame.

### Optional Stretch: Static 3D Gaussian Splatting (45 min on Colab T4)
- **Important Technical Reality Check:** True *4D dynamic* Gaussian Splatting on fast-moving YouTube dashcam clips frequently fails COLMAP camera pose recovery on free Colab due to moving traffic, forward-only motion, and rolling shutter.
- **What DOES work cleanly:** If you have a smooth 10–15 second **slow walking pan or drone orbit clip** of one Narges intersection/sidewalk:
  1. Extract `40–60` sharp frames (`ffmpeg -i clip.mp4 -vf fps=4 frames/%04d.png`).
  2. Mask moving cars/pedestrians using YOLOv8/SAM.
  3. Run **COLMAP** + **`nerfstudio` (`ns-train splatfacto`)** or **`gsplat`** on Colab T4 (`~10–15 min` training).
  4. Render a smooth 5-second 3D camera orbit to show real street geometry before cutting to your proposed redesign!

---

## 2. Before / After Architectural Redesign Prompts
> **GIW26 Guidelines Rule:** Always anchor redesign visuals on a **real South Teseen / Narges street screenshot** (Image-to-Image / Reference mode) and label every render clearly as **"Proposed Civil Engineering Concept"** — never present AI images as existing footage.

### Prompt A — Safe Perpendicular Refuge Crossing + Protected E-Scooter Connector (South Teseen)
> Photorealistic civil engineering architectural visualization of South Teseen Street in New Cairo, Egypt, viewed at eye level under bright afternoon sun, keeping the elevated concrete Cairo Monorail viaduct overhead and beige limestone New Cairo villas and office buildings in the background. In the foreground, a clean perpendicular raised pedestrian crosswalk with crisp white zebra stripes, a wide landscaped concrete central refuge island with 1:12 ADA wheelchair curb ramps, tactile yellow paving blocks, an overhead HAWK pedestrian signal gantry, and a clearly delineated green-painted 2-meter protected micro-mobility lane separated from cars by flexible white bollards, with commuters walking safely and riding e-scooters toward the Monorail station. Architectural photography, natural Egyptian daylight, ultra-realistic, no text, no watermarks.

### Prompt B — Continuous Safe Sidewalk Retrofit (Bollards + Level Garage Ramps + Shade/LEDs)
> Photorealistic urban design architectural visualization of a residential-commercial collector street in Narges, Fifth Settlement, New Cairo, Egypt, transforming a fragmented sidewalk into a continuous safe pedestrian spine. Clean level light-grey interlocking stone sidewalk running continuously and flat across residential building garage exits (acting as raised speed tables forcing exiting cars to yield), modern dark-grey steel anti-parking bollards lining the curb to prevent sidewalk parking, clear pedestrian walkway separated from ground-floor shopfronts, drought-tolerant native shade trees alongside sleek modular cantilevered solar-powered tensile shade canopies with integrated warm LED strip lights underneath, warm Cairo sandstone residential buildings, natural afternoon sunlight with realistic cast shadows on the pavement. Architectural visualization, sharp detail, realistic people walking and a wheelchair user moving smoothly.

### Prompt C — Evening Safety View (`7:30 PM` Solar Canopy LEDs + Safe-LTS Scooter Hub)
> Photorealistic dusk architectural visualization at 7:30 PM in New Cairo, Egypt, showing a quiet residential neighborhood entrance in Narges connected to a Monorail feeder path. Sleek solar-powered shade pergolas with bright warm-white integrated LED downlighting illuminate a continuous bollard-protected sidewalk, next to an organized 15-unit solar e-scooter and e-bike docking station on a quiet low-traffic internal street, clear pedestrian signage, female and student commuters walking and unlocking e-scooters comfortably in a well-lit, safe urban environment. Realistic twilight sky, natural architectural photography.
