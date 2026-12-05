#!/bin/bash
# after the v4 splat: DA3 on clip B (station pass, for the station-length scale check), then Difix on v4 raised/high
cd /content
until grep -q 'V4 EXIT' /content/v4.log 2>/dev/null; do sleep 20; done
python /content/da3_run.py --clip B --t0 0.5 --t1 19.5 --res 504 --tag B_v1 --no-gs > /content/da3_b.log 2>&1
grep "DA3 DONE" /content/da3_b.log | cut -c1-160 || tail -5 /content/da3_b.log
python /content/gs_train_v4.py --tag F_v4 --render-only --post --paths raised,high > /content/post4.log 2>&1
tail -4 /content/post4.log
echo POST4 EXIT
