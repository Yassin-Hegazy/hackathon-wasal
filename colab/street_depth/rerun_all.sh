#!/bin/bash
# Fresh VM, whole car-free chain in one go. Each stage leaves /content/dl/<stage>.zip and a "STAGE <name> DONE" line
# in /content/rerun.log, so results can be fetched as soon as they exist (the 2026-12-05 VM was lost with them on it).
cd /content
mkdir -p /content/dl
log() { echo "$(date -u +%T) $*"; }
bash /content/vm_setup4d.sh > /content/setup4d.log 2>&1 &
# concept-edit deps + weights (network only) in parallel
( pip install -q -U "diffusers>=0.36" bitsandbytes accelerate > /content/qwen_pip.log 2>&1
  python -c "from huggingface_hub import snapshot_download as s; print(s('Qwen/Qwen-Image-Edit-2509'))" >> /content/qwen_pip.log 2>&1
  echo QWEN WEIGHTS DONE >> /content/qwen_pip.log ) &
# 1. car/person masks (+ shadows) and ProPainter, once its venv exists
until grep -q 'DIFIX VENV DONE' /content/setup_difix.log 2>/dev/null; do sleep 15; done
log venv ready
python /content/inpaint_prep.py --clip F --t0 2 --t1 28 --fps 10 --width 960 --shadow 0.3 | tail -1
bash /content/inpaint_run.sh > /content/pp.log 2>&1
n=$(ls /content/inp/F/pp/frames/frames 2>/dev/null | wc -l)
[ "$n" -ge 250 ] || { log "PROPAINTER FAILED ($n)"; tail -20 /content/pp.log; exit 1; }
ffmpeg -y -loglevel error -framerate 10 -i /content/inp/F/frames/%05d.png -framerate 10 -i /content/inp/F/pp/frames/frames/%04d.png \
  -filter_complex '[0:v][1:v]hstack=inputs=2,scale=1440:-2' -c:v libx264 -crf 24 -pix_fmt yuv420p /content/dl/pp_side.mp4
log "STAGE pp DONE"
# 2. DA3 on the car-free frames (F) and on clip B (station pass, for the scale check)
until grep -q 'DA3 import OK' /content/setup4d.log 2>/dev/null; do sleep 15; done
python /content/da3_run.py --clip F --t0 2 --t1 28 --res 504 --tag F_v4 --no-gs --frames-dir /content/inp/F/pp/frames/frames --stride 2 --src-fps 10 > /content/da3_v4.log 2>&1
grep -q "DA3 DONE" /content/da3_v4.log || { log "DA3 F FAILED"; tail -20 /content/da3_v4.log; exit 1; }
python /content/da3_run.py --clip B --t0 0.5 --t1 19.5 --res 504 --tag B_v1 --no-gs > /content/da3_b.log 2>&1
grep -q "DA3 DONE" /content/da3_b.log && log "DA3 B ok" || log "DA3 B FAILED"
(cd /content/out4d && zip -q /content/dl/da3.zip F_v4/da3_pred.npz F_v4/run.json B_v1/da3_pred.npz B_v1/run.json)
log "STAGE da3 DONE"
# 3. the car-free splat
until grep -q 'SETUP4D DONE' /content/setup4d.log; do sleep 15; done
cp /content/wheels/gsplat-*.whl /content/dl/ 2>/dev/null
python /content/gs_train_v4.py --tag F_v4 --iters 15000 --width 960 > /content/gs4.log 2>&1
tail -4 /content/gs4.log
G=/content/out4d/F_v4/gs4
(cd /content/out4d && zip -q /content/dl/gs4.zip F_v4/gs4/renders/*.mp4 F_v4/gs4/stills/* F_v4/gs4/train.json F_v4/gs4/fused_depth.npz)
(cd /content/out4d && zip -q -0 /content/dl/gs4_ply.zip F_v4/gs4/splat.ply)
log "STAGE gs4 DONE"
# 4. concept edits
until grep -q 'QWEN WEIGHTS DONE' /content/qwen_pip.log; do sleep 15; done
python /content/qwen_edit.py /content/concepts --seeds 7,11 > /content/qwen_edit.log 2>&1
tail -5 /content/qwen_edit.log
(cd /content/concepts && zip -q /content/dl/concepts.zip *.png run.json)
log "STAGE concepts DONE"
# 5. Difix post-pass on the two fly-overs
python /content/gs_train_v4.py --tag F_v4 --render-only --post --paths raised,high > /content/post4.log 2>&1
tail -3 /content/post4.log
(cd /content/out4d && zip -q /content/dl/post.zip F_v4/gs4/renders/*_difix.mp4)
log "STAGE post DONE"
log ALL EXIT
