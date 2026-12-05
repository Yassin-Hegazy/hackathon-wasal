import subprocess
print(subprocess.run("date -u +%T; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader; tail -c 600 /content/pp.log; echo; "
  "for f in /content/setup4d.log /content/da3_v4.log /content/gs4.log /content/v4.log; do [ -f $f ] && { echo == $f; grep -v -E 'ALSA|warn|Warn' $f | tail -n 8 | cut -c1-400; }; done",
  shell=True, capture_output=True, text=True, errors="replace").stdout)
