#!/bin/bash
# Photoreal v3 (2026-12-06, fresh VM after photoreal_setup.sh): every stage leaves mp4s in /content/dl and a
# "STAGE <name> DONE" line in /content/pr3.log.
#   r1   concept3d frames (raised / high / crane, today + proposed) from the v5 splat -> Difix -> SegFormer sky clean
#        (removes the white roof-line halos)            -> dl/<path>_<before|after>_r1.mp4   (fallback if r2 is worse)
#   ref  Difix3D+-style distillation of the r1 'today' Difix views into the splat, with a sky-alpha loss -> splat_refined.ply
#   r2   the same renders from the refined splat -> Difix -> sky clean            -> dl/<path>_<before|after>_r2.mp4
cd /content/c3d; mkdir -p /content/dl
log() { echo "$(date -u +%T) $*"; }
DPY=/content/difix_venv/bin/python
PATHS3=${PATHS3:-rise,raised,high,crane}
U="--u-from 40 --u-to 86 --u-step 0.2"
until grep -q "PR SETUP DONE" /content/pr_setup.log 2>/dev/null; do sleep 10; done
log "setup done: $(tail -2 /content/pr_setup.log | tr '\n' ' ')"
python -c "from huggingface_hub import snapshot_download as s; print(s('nvidia/segformer-b5-finetuned-ade-640-640'))" > seg_dl.log 2>&1 &

round() {   # round ROOT TAG
  local R=$1 T=$2
  (cd $R && python /content/c3d/concept3d.py --root $R --width 1280 --frames ${PATHS3:-rise,raised,high,crane} $U > frames_$T.log 2>&1)
  grep -q "DONE concept3d frames" $R/frames_$T.log || { log "FRAMES $T FAILED"; tail -5 $R/frames_$T.log; return 1; }
  log "STAGE frames_$T DONE"
  wait
  for p in ${PATHS3//,/ }; do
    for m in before after; do
      $DPY difix_fix.py $R/out/frames/${p}_$m $R/out/frames/${p}_ref $R/out/difix/${p}_$m 2>&1 | grep -v Warning | tail -1
    done
    python skyfix.py --dirs $R/out/difix/${p}_before,$R/out/difix/${p}_after --masks $R/out/sky --clean $R/out/clean 2>&1 \
      | grep -E "^sky|Error|error" | tail -3
    for m in before after; do
      ffmpeg -y -loglevel error -framerate 25 -i $R/out/clean/${p}_$m/%05d.png -c:v libx264 -crf 16 -pix_fmt yuv420p \
        /content/dl/${p}_${m}_$T.mp4
      ffmpeg -y -loglevel error -framerate 25 -i $R/out/difix/${p}_$m/%05d.png -c:v libx264 -crf 18 -pix_fmt yuv420p \
        /content/dl/${p}_${m}_${T}_nosky.mp4
    done
    log "STAGE ${p}_$T DONE"
  done
}

round /content/c3d r1 || exit 1
python concept3d.py --root /content/c3d --width 1280 $U --cams-out out/cams.npz > cams.log 2>&1
grep -q "DONE concept3d cams" cams.log || { log CAMS FAILED; tail -5 cams.log; exit 1; }
python gs_refine.py --ply splat.ply --cams out/cams.npz --difix out/difix --sky out/sky --views raised,high,crane \
  --mode before --out out/splat_refined.ply --iters ${ITERS:-8000} > refine.log 2>&1
tail -3 refine.log
grep -q "DONE gs_refine" refine.log || { log REFINE FAILED; tail -20 refine.log; exit 1; }
cp out/splat_refined_refine.json /content/dl/
log "STAGE refine DONE"
mkdir -p /content/c3d2
cp da3_pred.npz run.json /content/c3d2/ && cp out/splat_refined.ply /content/c3d2/splat.ply
round /content/c3d2 r2 || exit 1
cp /content/c3d2/out/splat_concept.ply /content/dl/splat_concept_r2.ply 2>/dev/null
log "ALL EXIT"
