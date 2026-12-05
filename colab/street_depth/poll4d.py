# Colab cell: tail the 4D logs
import subprocess
print(subprocess.run("date -u +%H:%M:%S; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader; "
                     "for f in /content/setup4d.log /content/da3.log /content/gs.log; do [ -f $f ] && { echo == $f; tail -n 25 $f; }; done",
                     shell=True, capture_output=True, text=True).stdout)
print(subprocess.run("[ -f /content/full4d.log ] && { echo == full4d.log; tail -n 8 /content/full4d.log; }", shell=True, capture_output=True, text=True).stdout)
