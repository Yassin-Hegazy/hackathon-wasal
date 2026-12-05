#!/bin/bash
# After the crane Difix stage: stop the (optional) drive stage, write cameras, distil the Difix views into the today
# splat (gs_refine.py), render the refined splat along the raised path for a check. Log /content/pr_refine.log
cd /content/c3d
log() { echo "$(date -u +%T) $*"; }
until grep -q "STAGE crane_before DONE" /content/pr_difix.log; do sleep 20; done
pkill -f photoreal_difix.sh; pkill -f "difix_fix.py out/frames/drive"; sleep 5
log "difix stopped after crane"
python concept3d.py --root /content/c3d --width 1280 --u-from 40 --u-to 86 --u-step 0.2 --cams-out out/cams.npz > cams.log 2>&1
grep -q "DONE concept3d cams" cams.log || { log CAMS FAILED; tail -5 cams.log; exit 1; }
log cams done
python gs_refine.py --ply splat.ply --cams out/cams.npz --difix out/difix --views raised,high,crane --mode before \
  --out out/splat_refined.ply --iters ${ITERS:-4000} > refine.log 2>&1
tail -3 refine.log
grep -q "DONE gs_refine" refine.log || { log REFINE FAILED; exit 1; }
cp out/splat_refined.ply out/splat_refined_refine.json /content/dl/ 2>/dev/null
log "REFINE DONE"
