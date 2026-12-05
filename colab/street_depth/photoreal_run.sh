#!/bin/bash
# Photoreal pass (VM): concept3d frames (today / proposed) along the fly paths -> Difix (nvidia/difix_ref, reference =
# today's render from the dashcam pose at the same point) -> mp4 per path and mode in /content/dl. Log /content/pr_run.log
cd /content/c3d
mkdir -p /content/dl
log() { echo "$(date -u +%T) $*"; }
until grep -q "PR SETUP DONE" /content/pr_setup.log 2>/dev/null; do sleep 10; done
log setup done; tail -3 /content/pr_setup.log
PATHS_=${PATHS_:-raised,high,crane,drive}
python concept3d.py --root /content/c3d --width ${WIDTH:-1280} --frames $PATHS_ --u-from 40 --u-to 86 --u-step 0.2 > frames.log 2>&1
tail -3 frames.log
grep -q "DONE concept3d frames" frames.log || { log FRAMES FAILED; exit 1; }
log "STAGE frames DONE"
for p in ${PATHS_//,/ }; do
  for m in before after; do
    /content/difix_venv/bin/python difix_fix.py out/frames/${p}_$m out/frames/${p}_ref out/difix/${p}_$m 2>&1 | grep -v Warning | tail -2
    ffmpeg -y -loglevel error -framerate 25 -i out/difix/${p}_$m/%05d.png -c:v libx264 -crf 16 -pix_fmt yuv420p /content/dl/${p}_${m}_difix.mp4
    ffmpeg -y -loglevel error -framerate 25 -i out/frames/${p}_$m/%05d.png -c:v libx264 -crf 18 -pix_fmt yuv420p /content/dl/${p}_${m}_raw.mp4
  done
  (cd out && zip -q -r /content/dl/difix_${p}.zip difix/${p}_before difix/${p}_after)
  log "STAGE $p DONE"
done
log ALL EXIT
