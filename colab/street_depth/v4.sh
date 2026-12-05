#!/bin/bash
# car-free pipeline: wait for ProPainter -> DA3 on the inpainted 5 fps frames -> v4 splat (raw renders, Difix stills)
cd /content
until grep -q 'PP EXIT' /content/pp.log 2>/dev/null; do sleep 15; done
n=$(ls /content/inp/F/pp/frames/frames 2>/dev/null | wc -l)
[ "$n" -ge 250 ] || { echo "PROPAINTER FAILED ($n frames)"; exit 1; }
python /content/da3_run.py --clip F --t0 2 --t1 28 --res 504 --tag F_v4 --no-gs --frames-dir /content/inp/F/pp/frames/frames --stride 2 --src-fps 10 > /content/da3_v4.log 2>&1
grep -q "DA3 DONE" /content/da3_v4.log || { echo "DA3 FAILED"; tail -20 /content/da3_v4.log; exit 1; }
grep "DA3 DONE" /content/da3_v4.log | cut -c1-200
until grep -q 'SETUP4D DONE' /content/setup4d.log; do sleep 15; done
python /content/gs_train_v4.py --tag F_v4 --iters 15000 --width 960 > /content/gs4.log 2>&1
tail -6 /content/gs4.log
echo V4 EXIT
