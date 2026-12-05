import subprocess
print(subprocess.run("date -u +%H:%M; for f in /content/rerun.log /content/b3.log; do echo == $f; tail -n 6 $f; done; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader; ps aux | grep -E 'difix|qwen_edit|gs_train' | grep -v grep | awk '{print $12,$13,$14,$15}' | head",
                     shell=True, capture_output=True, text=True).stdout)
