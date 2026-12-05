#!/bin/bash
# car-free pipeline, round 2: masks now include car shadows -> ProPainter -> DA3 on inpainted 5 fps -> v4 splat
cd /content
python /content/inpaint_prep.py --clip F --t0 2 --t1 28 --fps 10 --width 960 --shadow 0.3 > /content/prep_b.log 2>&1
grep "INPAINT PREP DONE" /content/prep_b.log || { echo "PREP FAILED"; tail -20 /content/prep_b.log; exit 1; }
rm -rf /content/inp/F/pp
bash /content/inpaint_run.sh > /content/pp.log 2>&1
n=$(ls /content/inp/F/pp/frames/frames 2>/dev/null | wc -l)
[ "$n" -ge 250 ] || { echo "PROPAINTER FAILED ($n frames)"; tail -20 /content/pp.log; exit 1; }
echo PP OK $n
python /content/da3_run.py --clip F --t0 2 --t1 28 --res 504 --tag F_v4 --no-gs --frames-dir /content/inp/F/pp/frames/frames --stride 2 --src-fps 10 > /content/da3_v4.log 2>&1
grep -q "DA3 DONE" /content/da3_v4.log || { echo "DA3 FAILED"; tail -20 /content/da3_v4.log; exit 1; }
grep "DA3 DONE" /content/da3_v4.log | cut -c1-200
until grep -q 'SETUP4D DONE' /content/setup4d.log; do sleep 15; done
python /content/gs_train_v4.py --tag F_v4 --iters 15000 --width 960 > /content/gs4.log 2>&1
tail -6 /content/gs4.log
echo V4 EXIT
