import subprocess
print(subprocess.run("ps aux | grep -E 'rerun|run_q|run_b3|da3_run|gs_train|propainter|qwen' | grep -v grep | cut -c1-170; nvidia-smi --query-gpu=memory.used --format=csv,noheader; ls /content/*.log; tail -3 /content/rerun5.log", shell=True, capture_output=True, text=True, errors="replace").stdout)
