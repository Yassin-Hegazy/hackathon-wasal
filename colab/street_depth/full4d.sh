#!/bin/bash
cd /content
python /content/da3_run.py --clip F --t0 2 --t1 28 --fps 3 --res 504 --tag F_full --no-gs > /content/da3.log 2>&1
grep "DA3 DONE" /content/da3.log || { echo "DA3 FAILED"; tail -20 /content/da3.log; exit 1; }
python /content/gs_train.py --tag F_full --iters 7000 --width 960 > /content/gs.log 2>&1
tail -5 /content/gs.log
echo FULL4D EXIT
