import subprocess
print(subprocess.run("date -u +%H:%M; tail -n 3 /content/c3d/videos.log; tail -n 3 /content/rerun5.log; tail -n 2 /content/b3.log; ls /content/dl | grep -E \"post5|c3d|concepts3\"; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader; ps aux | grep -E \"difix|qwen|concept3d\" | grep -v grep | wc -l", shell=True, capture_output=True, text=True).stdout)
