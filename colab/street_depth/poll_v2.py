# Colab cell: tail setup / DA3 / splat v2 logs
import subprocess
print(subprocess.run("date -u +%H:%M:%S; nvidia-smi --query-gpu=name,memory.used,utilization.gpu --format=csv,noheader; "
  "for f in /content/setup4d.log /content/setup_difix.log /content/da3.log /content/gs.log /content/full4d.log; do [ -f $f ] && { echo == $f; grep -v -i -E 'warn|deprecat' $f | tail -n 12; }; done",
  shell=True, capture_output=True, text=True).stdout[-6000:])
