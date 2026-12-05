#!/bin/bash
# Helper to drive the Colab session from Windows: wsl -- bash c.sh <cmd> [args]
#   setup | upload | smoke | run | status | log | fetch | stop | any colab subcommand
set -o pipefail
C=/root/.local/bin/colab
S=wasl
R=/mnt/c/Users/pc/Documents/_PersonalProjects/hackathon
D=$R/colab/street_depth
q() { grep -v -i keyring; }
case "$1" in
  setup)  $C exec -s $S -f $D/vm_setup.py 2>&1 | q | tail -40 ;;
  upload)
    for f in F_arterial_eastbound_2026-09_0840-0910.mp4 B_arterial_eastbound_station_0250-0310.mp4 H_aziz_masry_pedestrians_in_road_0005-0030.mp4; do
      $C upload -s $S "$R/data/raw/footage/cuts/$f" "/content/clips/$f" 2>&1 | q | tail -1
    done
    $C upload -s $S $D/vm_run.py /content/vm_run.py 2>&1 | q | tail -1 ;;
  bg)     $C upload -s $S $D/vm_setup.py /content/vm_setup.py 2>&1 | q | tail -1
          $C upload -s $S $D/vm_run.py /content/vm_run.py 2>&1 | q | tail -1
          $C exec -s $S -f $D/launch_setup.py 2>&1 | q | tail -3 ;;
  up)     shift; $C upload -s $S "$@" 2>&1 | q | tail -1 ;;   # up LOCAL REMOTE
  poll)   $C exec -s $S -f $D/poll.py 2>&1 | q | tail -${2:-60} ;;
  exec)   shift; $C exec -s $S -f "$1" 2>&1 | q | tail -${2:-60} ;;
  *)      $C "$@" 2>&1 | q ;;
esac
