import subprocess
print(subprocess.run("tail -c 1500 /content/qwen_edit.log; echo; tail -3 /content/qwen_pip.log; ls -la /content/concepts | tail -15; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv", shell=True, capture_output=True, text=True, errors="replace").stdout)
