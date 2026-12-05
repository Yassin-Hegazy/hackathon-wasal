#!/bin/bash
cd /content
python /content/gs_train.py --tag F_full --iters 7000 --width 960 --render-only > /content/gs.log 2>&1
tail -5 /content/gs.log
echo FULL4D EXIT
