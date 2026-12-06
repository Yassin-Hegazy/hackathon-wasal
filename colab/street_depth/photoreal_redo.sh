#!/bin/bash
# Second VM (the first was terminated mid-run): crane frames + Difix, then distil raised/high/crane Difix views into the
# today splat. raised/high Difix videos come back from the local copies (/content/up). Log /content/pr_redo.log
cd /content/c3d; mkdir -p /content/dl out/difix
log() { echo "$(date -u +%T) $*"; }
python concept3d.py --root /content/c3d --width 1280 --frames crane --u-from 40 --u-to 86 --u-step 0.2 > frames.log 2>&1
grep -q "DONE concept3d frames" frames.log || { log FRAMES FAILED; tail -5 frames.log; exit 1; }
log "STAGE frames DONE"
for m in after before; do
  /content/difix_venv/bin/python difix_fix.py out/frames/crane_$m out/frames/crane_ref out/difix/crane_$m 2>&1 | grep -v Warning | tail -1
  ffmpeg -y -loglevel error -framerate 25 -i out/difix/crane_$m/%05d.png -c:v libx264 -crf 16 -pix_fmt yuv420p /content/dl/crane_${m}_difix.mp4
  log "STAGE crane_$m DONE"
done
until [ -s /content/up/high_before_difix.mp4 ] && [ -s /content/up/raised_before_difix.mp4 ]; do sleep 10; done
for v in raised high; do
  mkdir -p out/difix/${v}_before
  ffmpeg -y -loglevel error -i /content/up/${v}_before_difix.mp4 -start_number 0 out/difix/${v}_before/%05d.png
  log "$v frames $(ls out/difix/${v}_before | wc -l)"
done
python concept3d.py --root /content/c3d --width 1280 --u-from 40 --u-to 86 --u-step 0.2 --cams-out out/cams.npz > cams.log 2>&1
grep -q "DONE concept3d cams" cams.log || { log CAMS FAILED; tail -5 cams.log; exit 1; }
log "STAGE cams DONE"
python gs_refine.py --ply splat.ply --cams out/cams.npz --difix out/difix --views raised,high,crane --mode before \
  --out out/splat_refined.ply --iters ${ITERS:-4000} > refine.log 2>&1
tail -4 refine.log
grep -q "DONE gs_refine" refine.log || { log REFINE FAILED; exit 1; }
cp out/splat_refined.ply out/splat_refined_refine.json /content/dl/
log "STAGE refine DONE"
