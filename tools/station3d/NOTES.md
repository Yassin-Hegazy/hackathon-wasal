# WASL · El-Narges station

## Presenting

From the hackathon-3d worktree run `python -m http.server 8770 -b 127.0.0.1 -d web`. Open [the scene](http://127.0.0.1:8770/scene.html). Press **C** or click Flight for the 40-second presentation. C, Esc or a pointer press returns to the previous view. The standalone default is South 90th. Embed retains the catchment default. For a lower GPU load append `?ao=0`. Three.js and the data are local. The silent video backup is [gala_flythrough.mp4](../../web/media/gala_flythrough.mp4). No network asset or decoder download is needed.

The street is an approximate architectural reconstruction. The transit impacts are model outputs. The vehicles illustrate connectivity and movement. Counts, signal timings, travel speeds and elapsed time in the film should never be read as measurements or service commitments.

## Coordinate registration and heights

I used the supplied OpenCV intrinsics and camera-to-ENU rotations, including separate horizontal and vertical focal lengths. The projection in fit.py is (point minus camera position) times the rotation, followed by perspective division. Labels are hand-picked on 640 by 360 copies. The script reports values in clip F coordinates and never adjusts a camera. For the browser, X is east, Y is up and Z is south. The whole reconstruction and all comparison cameras share a single similarity transform. Three.js applies scale 1.20, rotation −0.014 rad about Y and translation (52, 0, −3.2) in map metres. This cancels in perspective comparisons.

The west end in F is around −86 m and the east deck corner around −1.75 m. Using OSM ends around −60 and +58 directly with those cameras produces large discrepancies. I used the visible roof extent in the supplied georeferenced near-ground image (roughly −51 to +50) and OSM bearing to choose the similarity. The OSM envelope is longer than that roof. Outside the local approach the guideway blends into the midpoint of the two OSM track lines. Existing map layers, routes and building coordinates keep their original projection. Frame alignment does not validate absolute geolocation. The supplied monocular scale warning of about 15% and lateral drift of 1–2 m are material. The empirical 20% scale correction exceeds that nominal uncertainty. A surveyed tie point and level are needed for engineering dimensions.

| Feature | Clip units above nominal road | Displayed metres | Constraint |
|---|---:|---:|---|
| West deck top | 9.23 | 11.08 | West outer corner triangulated |
| Final approach pier cap | 14.90 | 17.88 | Top centre triangulated |
| Beam running surface at station | 16.55 | 19.86 | Cap plus estimated 1.65 section depth, checked on approach skyline |
| Roof eave | 21.0 | 25.2 | Panel corner triangulated |
| Raised crown | 25.1 | 30.12 | Highest visible end ridge |
| Footbridge underside | 7.97 | 9.56 | Near truss corner |
| Stair roof at landing | 12.91 | 15.49 | Near crest |

The western cap levels rise through 11.88, 12.17, 12.61, 13.33, 14.04, 14.24 and 14.90 in clip units. The intermediate widths, beam depth and rail taper are estimates. Small height changes can also be explained by lateral shifts. The road datum stays flat. Clip units and displayed metres should not be confused with independent height observations.

## Validation

Reference material stays in the ignored reference folder. Clip F is خروجة 5roga on YouTube. The cab view is I Was There / Evan Davis. See [credits](../../reference/CREDITS.md) for the drone, eastbound 4K and westbound references. No source frames are used as textures or inserted into the film. The web scene retains the original building and imagery credits.

* The first 12-view run marked 44 landmarks. Mean radial error was 0.416% of width and maximum 1.933%. I added the visible pier plinth and compared the shaft base at its top instead of pavement level. On the second pass, mean was 0.339%, p95 0.658%, max 1.205%. Subsequent geometry passes retained these values. Some marks are semantic proxies such as the centre of a cap. They measure fit to named features and do not cover every silhouette.
* The sky scan uses vertical or horizontal rays every nine source pixels, with a blue-channel mask in designated clear portions of the frame. It measures absolute distance along each ray, normalized by 1920. Samples on one edge are correlated. The western beam test added frames 25 and 32 to 36 and 46. Across 241 columns pass 4 had mean 0.483%, p95 2.448%, worst 3.75%. After refining the western profile pass 5 had mean 0.354%, p95 0.885%, worst 1.354%.
* F059 and F096 were excluded from fitting. The marks in blind.py were committed before rendering those cameras. F059 averaged 0.435% over eight marks and F096 averaged 0.519% over two. Pooled mean 0.452%, maximum 0.673%. The adjacent frames come from the same drive. This is a test of interpolation within the drive.
* A second, stricter check scored five visible edge segments on those same two frames without changing the geometry. Of 155 rays, 102 were within 2%. Mean 1.789%, p95 4.286%, maximum 4.896%. F059 roof and eave averaged 0.70% and 0.62%. F096 tower averaged 0.91%, bridge roof 3.28% and station edge 3.92%. These last two fail the desired tolerance. The full structure has not been verified to 2%. The holdouts remain untouched.
* Local sheets are [first pass](../../reference/v1-sheet-0.jpg), [second](../../reference/v2-sheet-0.jpg), [street life](../../reference/v3-sheet-0.jpg), [approach iteration](../../reference/v4-guide.jpg), [final approach](../../reference/v5-guide.jpg), [final landmarks 1](../../reference/v5-sheet-0.jpg), [2](../../reference/v5-sheet-1.jpg), [3](../../reference/v5-sheet-2.jpg), [blind marks](../../reference/blind-sheet-0.jpg) and [blind edge scans](../../reference/blind-contours.jpg). Each landmark pass has three sheets numbered 0–2. Orange is the source observation, cyan the prediction.

## Review log and assumptions

1. Reviewed 12 matched views. The initial version showed a road through the stairs, uniform slabs, a heavy truss landing, a sparse guideway and a road ending in the frame. Realigned the kerb, added a service road and opposite carriageway, modelled soffit services and shaded recesses, changed the landing and added gantry and walkway parts.
2. Reviewed the timed flight from 35 positions. The camera crossed a wall, the interior was blank, a support conflicted with access, the skyline cut off and vehicles looked like blocks. Routed the camera through an opening, added platform gates and finishes from the cab reference, connected the concourse, extended haze and bevelled vehicle bodies.
3. Reviewed the flight again. The walk phase and arrival were late or hard to see, passengers stood still, the dusk facade disappeared, the turn looked straight up and the low-level approach had edge drift. Retimed the crossing and train, animated passengers and doors, added lighting, redirected the camera toward the shuttle and fit the western grade. Fractional-second checks covered both platform transitions and the turn. The encoded output was reviewed separately.

The repeated details are parametric. Assumptions include the unseen north and east faces, central roof infill, rib and panel spacing, wall thicknesses, supports and foundations, landing widths, access opening, stair count, escalator divider, mirrored stairs, service enclosures, conduits, railings, screen-door positions, platform finishes, bench layout, simplified bilingual signage, pole graphics, cladding and glazing colours. The far approach profile, pier intervals outside the measured section and exact clearance are illustrative. The stair tower uses stepped flights and a handrail divider. It does not simulate moving escalator machinery.

Kerbs, tree species and placement, service lanes, street furniture, asphalt textures and lane offsets are visual estimates. Nearby massing comes from the provided GBA data with procedural facade openings. Lamp pools, interior strips, sunset colours, haze, soft contact shadows, road grain and ambient occlusion are artistic lighting choices. Sun direction interpolates the packaged solar data through 08:00, 13:30 and 19:30. A single session can show the full day in the flight.

The four-car train, colours, dimensions, acceleration, dwell, doors and passenger paths are illustrative. The road actors use synthetic spacing and braking. They have no collision solver. The feeder paths use the current budget's GeoJSON, with a short stop setback, a reversed return journey, staggered service and boarding at the station end. Neither the dwell nor the return path is a published operating plan. Small overlaps, foot sliding and clipped curb approaches remain possible. Pedestrians, cars, trees and buildings are deliberately simplified for live rendering.

The crossing follows the inherited concept location about 100 m west of the station. It is distinct from the engine's nearest station crossing candidate. Its physical layout remains demonstrative for every budget. Both carriageways, refuge, posts and lane dimensions approximate the local concept. The lamp order follows the [FHWA hybrid beacon sequence, Exhibit 5-13](https://highways.dot.gov/sites/fhwa.dot.gov/files/2022-06/fhwasa13027.pdf#page=90). Live timings after the build are 4 s flashing amber, 3 s steady amber, 7 s steady red with walk, 16 s alternating red during clearance and 12 s idle. The flight accelerates this demonstration by 1.5×. No controller plan was available. The crossing walker demonstrates the first stage only.

## Reproduction

Use a Python environment with NumPy, SciPy and Pillow for fitting. Use Node with Playwright on the module path, Chrome, and FFmpeg for capture. All commands below run from the worktree root with the local server active. No Playwright, Python or FFmpeg dependency is required inside the deployed web page. The original pre-change capture uses the local Git object 9e5adee. Before and after use the same streetView(72) call at 13:30 with labels hidden.

```
python tools/station3d/fit.py
node tools/station3d/capture.cjs comparison
python tools/station3d/compare.py comparison
python tools/station3d/guideway.py comparison
node tools/station3d/capture.cjs blind
python tools/station3d/compare.py blind
python tools/station3d/contours.py
node tools/station3d/capture.cjs before-match
node tools/station3d/capture.cjs after-match
node tools/station3d/capture.cjs smoke
node tools/station3d/capture.cjs gpu
node tools/station3d/capture.cjs bench
node tools/station3d/capture.cjs movie
ffmpeg -r 60 -i reference/movie.264 -c copy -movflags +faststart web/media/gala_flythrough.mp4
```

The film uses WebCodecs AVC with a four-frame submission queue, 60 fps fixed timestamps, hardware preference and no audio. Only one capture process was run at a time. [Before](before-match.jpg) and [after](after-match.jpg) are the only new image files in Git. New tracked files excluding the video total under 1.2 MB. Session evidence, including [the 40-frame review](../../reference/movie-final.jpg), is kept locally. Playback was checked by decoding the film with FFmpeg. It reports H.264 at 1920×1080, 60/1 fps, 2,400 frames and 40.000 seconds. File size is 82,479,427 bytes.

## Performance and integration

Windows Chrome headless on ANGLE D3D11, GeForce RTX 4050 Laptop GPU, 1920×1080, ambient occlusion enabled. Local HTTP navigation to scene initialization took about 2.1 s. This excludes the chapter camera transition. Eight 60-frame batches with synchronous centre-pixel readback rendered at 83.3, 88.8, 83.1, 88.2, 72.7, 77.1, 80.8 and 81.3 fps. These measure renderer throughput at seconds 0, 6, 11, 17, 21, 26, 31 and 38. Projector refresh and concurrent optimizer load may reduce actual display rates. GPU-wide memory use sampled during the render was about 2.4 GB. Peak system RAM was not instrumented.

The final live flight averaged 118.45 browser animation callbacks/s over 40 seconds, with five-second windows of 117.6, 111.4, 113.8, 140.2, 119.6, 116.8, 116.4 and 111.8. Use the stricter synchronized rates above when budgeting GPU time. The flight restored the previous scene. The smoke test exercised the standalone page, embed, all five chapters, tier changes, both scenario requests, time changes, C, Escape and the Flight button. All passed. The four same-origin message keys remain wasl_tier, wasl_scenario, wasl_time and wasl_chapter. The scene loads from localhost. For the early camera checks Playwright served the same local files via interception while a duplicate server blocked the port. The final MP4, timing tests and smoke checks used the actual HTTP server.
