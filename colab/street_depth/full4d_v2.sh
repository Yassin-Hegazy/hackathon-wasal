#!/bin/bash
cd /content
FPS=${FPS:-5}
until grep -q 'DA3 import OK' /content/setup4d.log 2>/dev/null; do sleep 10; done
python /content/da3_run.py --clip F --t0 2 --t1 28 --fps $FPS --res 504 --tag F_v2 --no-gs > /content/da3.log 2>&1
if ! grep -q "DA3 DONE" /content/da3.log; then
  echo "DA3 at ${FPS} fps failed, retry at 4 fps"; tail -5 /content/da3.log
  python /content/da3_run.py --clip F --t0 2 --t1 28 --fps 4 --res 504 --tag F_v2 --no-gs > /content/da3.log 2>&1
  grep "DA3 DONE" /content/da3.log || { echo "DA3 FAILED"; tail -20 /content/da3.log; exit 1; }
fi
grep "DA3 DONE" /content/da3.log | cut -c1-300
until grep -q 'SETUP4D DONE' /content/setup4d.log; do sleep 10; done
python /content/gs_train_v2.py --tag F_v2 --iters 15000 --width 960 > /content/gs.log 2>&1
tail -8 /content/gs.log
echo FULL4D EXIT
