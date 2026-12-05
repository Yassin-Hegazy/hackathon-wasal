#!/bin/bash
cd /content
pip install -q addict 2>&1 | tail -1
python /content/da3_run.py --clip F --t0 8 --t1 15 --fps 4 --res 504 --tag smoke_F 2>&1 | grep -v -i "warn" 
echo DA3 SMOKE EXIT $?
