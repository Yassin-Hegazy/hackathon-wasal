#!/bin/bash
cd /content/ProPainter
date -u
MPLBACKEND=Agg /content/difix_venv/bin/python inference_propainter.py -i /content/inp/F/frames -m /content/inp/F/masks -o /content/inp/F/pp --width 960 --height 544 --fp16 --subvideo_length 50 --save_frames --save_fps 10
echo PP rc $?
ls /content/inp/F/pp/frames/frames | wc -l
date -u
echo PP EXIT
