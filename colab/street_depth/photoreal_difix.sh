#!/bin/bash
# Difix each path as soon as concept3d --frames has finished it ("frames <path> N" in frames.log). Log /content/pr_difix.log
cd /content/c3d
log() { echo "$(date -u +%T) $*"; }
for p in ${PATHS_:-raised high crane drive}; do
  until grep -q "^frames $p " frames.log; do sleep 20; done
  for m in after before; do
    /content/difix_venv/bin/python difix_fix.py out/frames/${p}_$m out/frames/${p}_ref out/difix/${p}_$m 2>&1 | grep -v Warning | tail -2
    ffmpeg -y -loglevel error -framerate 25 -i out/difix/${p}_$m/%05d.png -c:v libx264 -crf 16 -pix_fmt yuv420p /content/dl/${p}_${m}_difix.mp4
    ffmpeg -y -loglevel error -framerate 25 -i out/frames/${p}_$m/%05d.png -c:v libx264 -crf 18 -pix_fmt yuv420p /content/dl/${p}_${m}_raw.mp4
    log "STAGE ${p}_$m DONE"
  done
done
log ALL EXIT
