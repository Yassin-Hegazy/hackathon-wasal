#!/bin/bash
# web/media/street_photoreal.mp4: today -> proposed wipes at three heights (raised 1.5 m, high 4 m, crane 9 m), from the
# Difix-cleaned splat renders in colab/out4d/photoreal (concept3d.py --frames + difix_fix.py). 1280x720, no audio.
cd "$(dirname "$0")/../.." && P=colab/out4d/photoreal
FONT="C\:/Windows/Fonts/segoeui.ttf"
lab(){ echo "drawtext=fontfile='$FONT':text='$1':x=24:y=24:fontsize=24:fontcolor=white:box=1:boxcolor=black@0.4:boxborderw=8"; }
fit="scale=1294:720:flags=lanczos,crop=1280:720,fps=30,format=yuv420p,setsar=1"
args=(); fc=""; k=0; parts=""
for v in raised high crane; do
  args+=(-i $P/${v}_before_difix.mp4 -ss 2.4 -i $P/${v}_after_difix.mp4)   # after starts where the wipe starts: same pose
  fc+="[$k:v]$fit,$(lab 'Today')[b$v];[$((k+1)):v]$fit,$(lab 'Proposed (AI-enhanced render)')[a$v];[b$v][a$v]xfade=transition=wiperight:duration=1.2:offset=2.4[w$v];"
  k=$((k+2)); parts+="[w$v]"
done
fc+="${parts}concat=n=3:v=1:a=0[v]"
ffmpeg -v error -y "${args[@]}" -filter_complex "$fc" -map "[v]" -an -c:v libx264 -preset slow -crf 26 -pix_fmt yuv420p \
  -movflags +faststart web/media/street_photoreal.mp4 && ls -la web/media/street_photoreal.mp4
