#!/bin/bash
cd /content
python /content/gs_train_v3.py --tag F_v2 --iters 15000 --width 960 > /content/gs3.log 2>&1
tail -5 /content/gs3.log
echo V3 EXIT
