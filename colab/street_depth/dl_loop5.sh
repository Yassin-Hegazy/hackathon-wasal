#!/bin/bash
# Local (Git Bash): poll the rerun chain and download each stage's output as soon as its STAGE marker appears.
export MSYS_NO_PATHCONV=1
D=/mnt/c/Users/pc/Documents/_PersonalProjects/hackathon/colab/street_depth
L=/mnt/c/Users/pc/Documents/_PersonalProjects/hackathon/colab/out4d/v4
mkdir -p /c/Users/pc/Documents/_PersonalProjects/hackathon/colab/out4d/v4
declare -A got
get() { timeout 900 wsl -- /root/.local/bin/colab download -s wasl "/content/dl/$1" "$L/$1" 2>&1 | grep -v -i keyring | tail -1; }
for i in $(seq 1 150); do
  o=$(timeout 170 wsl -- bash $D/c.sh exec $D/poll_v5.py 60 2>&1)
  for st in pp5 gs5 post5 concepts3; do
    if [ -z "${got[$st]}" ] && echo "$o" | grep -q "STAGE $st DONE"; then
      got[$st]=1; echo "$(date -u +%T) stage $st done"
      case $st in
        pp5) get pp5_sheet.jpg; get pp5_side.mp4 ;;
        gs5) get gs5.zip; get gs5_ply.zip ;;
        post5) get post5.zip ;;
        concepts3) get concepts3.zip ;;
        post) get post.zip ;;
      esac
    fi
  done
  if echo "$o" | grep -q -E "ALL EXIT B3|FAILED|Session 'wasl' not found"; then echo "$o" | tail -30; break; fi
  sleep 60
done
