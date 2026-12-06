#!/bin/bash
# Round 2 of photoreal_v3.sh, trimmed to the frames the video uses (Difix runs ~3 s a frame at 1280 on an L4):
# rise 0-69 (2.8 s), crane 0-144 (5.8 s), raised / high all. Waits for gs_refine to finish. Log /content/pr3b.log
cd /content/c3d
log() { echo "$(date -u +%T) $*"; }
DPY=/content/difix_venv/bin/python
until grep -q "DONE gs_refine\|Traceback" refine.log 2>/dev/null; do sleep 15; done
grep -q "DONE gs_refine" refine.log || { log "REFINE FAILED"; tail -20 refine.log; exit 1; }
tail -2 refine.log; cp out/splat_refined_refine.json /content/dl/
log "STAGE refine DONE"
R=/content/c3d2; mkdir -p $R
cp da3_pred.npz run.json $R/ && cp out/splat_refined.ply $R/splat.ply
python concept3d.py --root $R --width 1280 --frames rise,raised,high,crane --u-from 40 --u-to 86 --u-step 0.2 > $R/frames_r2.log 2>&1
grep -q "DONE concept3d frames" $R/frames_r2.log || { log "FRAMES r2 FAILED"; tail -5 $R/frames_r2.log; exit 1; }
for s in before after ref; do
  find $R/out/frames/rise_$s -name '*.png' | awk -F/ '{n=$NF; sub(".png","",n); if (n+0 >= 70) print}' | xargs -r rm
  find $R/out/frames/crane_$s -name '*.png' | awk -F/ '{n=$NF; sub(".png","",n); if (n+0 >= 145) print}' | xargs -r rm
done
log "STAGE frames_r2 DONE"
for p in rise raised high crane; do
  for m in before after; do
    [ $p = rise ] && [ $m = after ] && continue
    $DPY difix_fix.py $R/out/frames/${p}_$m $R/out/frames/${p}_ref $R/out/difix/${p}_$m 2>&1 | grep -v Warning | tail -1
  done
  dirs=$R/out/difix/${p}_before; [ $p != rise ] && dirs=$dirs,$R/out/difix/${p}_after
  python skyfix.py --dirs $dirs --masks $R/out/sky --clean $R/out/clean 2>&1 | grep -E "^sky|Error|error" | tail -3
  for m in before after; do
    [ -d $R/out/clean/${p}_$m ] || continue
    ffmpeg -y -loglevel error -framerate 25 -i $R/out/clean/${p}_$m/%05d.png -c:v libx264 -crf 16 -pix_fmt yuv420p /content/dl/${p}_${m}_r2.mp4
    ffmpeg -y -loglevel error -framerate 25 -i $R/out/difix/${p}_$m/%05d.png -c:v libx264 -crf 18 -pix_fmt yuv420p /content/dl/${p}_${m}_r2_nosky.mp4
  done
  log "STAGE ${p}_r2 DONE"
done
log "ALL EXIT"
