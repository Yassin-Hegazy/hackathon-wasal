import subprocess
print(subprocess.run("date -u +%T; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader; tail -c 1500 /content/pp.log; echo; tail -n 4 /content/setup4d.log", shell=True, capture_output=True, text=True).stdout)
