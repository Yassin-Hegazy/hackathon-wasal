#!/bin/bash
# v5 street splat: ProPainter removes only MOVING traffic (+ people); parked cars stay real (moving_masks.py, from DA3 on
# the raw frames). Waits for the v4 chain (rerun_all.sh) to finish, then pp -> DA3 -> splat -> Difix post. Each stage
# leaves /content/dl/<x>.zip and "STAGE <x> DONE" in /content/rerun5.log.
cd /content
log() { echo "$(date -u +%T) $*"; }
until grep -q 'ALL EXIT' /content/rerun.log 2>/dev/null; do sleep 15; done
log v4 chain finished
rm -rf /content/inp/F/pp
python /content/inpaint_prep.py --clip F --t0 2 --t1 28 --fps 10 --width 960 --shadow 0.3 --moving /content/moving_F.npz | tail -1
bash /content/inpaint_run.sh > /content/pp5.log 2>&1
n=$(ls /content/inp/F/pp/frames/frames 2>/dev/null | wc -l)
[ "$n" -ge 250 ] || { log "PROPAINTER FAILED ($n)"; tail -20 /content/pp5.log; log "ALL EXIT V5"; exit 1; }
python /content/pp_sheet.py > /dev/null 2>&1; cp /content/pp_sheet.jpg /content/dl/pp5_sheet.jpg
ffmpeg -y -loglevel error -framerate 10 -i /content/inp/F/frames/%05d.png -framerate 10 -i /content/inp/F/pp/frames/frames/%04d.png \
  -filter_complex '[0:v][1:v]hstack=inputs=2,scale=1440:-2' -c:v libx264 -crf 24 -pix_fmt yuv420p /content/dl/pp5_side.mp4
log "STAGE pp5 DONE"
python /content/da3_run.py --clip F --t0 2 --t1 28 --res 504 --tag F_v5 --no-gs --frames-dir /content/inp/F/pp/frames/frames --stride 2 --src-fps 10 > /content/da3_v5.log 2>&1
grep -q "DA3 DONE" /content/da3_v5.log || { log "DA3 F5 FAILED"; tail -20 /content/da3_v5.log; log "ALL EXIT V5"; exit 1; }
python /content/gs_train_v4.py --tag F_v5 --iters 15000 --width 960 --inp-masks /content/inp/F > /content/gs5.log 2>&1
tail -4 /content/gs5.log
(cd /content/out4d && zip -q /content/dl/gs5.zip F_v5/da3_pred.npz F_v5/run.json F_v5/gs4/renders/*.mp4 F_v5/gs4/stills/* F_v5/gs4/train.json F_v5/gs4/fused_depth.npz)
(cd /content/out4d && zip -q -0 /content/dl/gs5_ply.zip F_v5/gs4/splat.ply)
log "STAGE gs5 DONE"
python /content/gs_train_v4.py --tag F_v5 --render-only --post --paths raised,high > /content/post5.log 2>&1
tail -3 /content/post5.log
(cd /content/out4d && zip -q /content/dl/post5.zip F_v5/gs4/renders/*_difix.mp4)
log "STAGE post5 DONE"
log "ALL EXIT V5"
