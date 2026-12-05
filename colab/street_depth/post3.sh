#!/bin/bash
cd /content
python /content/gs_train_v3.py --tag F_v2 --render-only --post --paths raised,high > /content/post3.log 2>&1
tail -4 /content/post3.log
echo POST EXIT
