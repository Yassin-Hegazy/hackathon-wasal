#!/bin/bash
# retry a second L4 session (wasl3d) until Colab grants one, up to ~2 h
C=/root/.local/bin/colab
$C stop -s wasl3d 2>&1 | grep -v -i keyring | tail -1
for i in $(seq 1 40); do
  out=$($C new -s wasl3d --gpu L4 2>&1 | grep -v -i keyring | tail -2)
  echo "$(date -u +%H:%M) try $i: $out"
  if echo "$out" | grep -q "READY"; then echo "GOT L4"; exit 0; fi
  sleep 180
done
echo "NO L4"
