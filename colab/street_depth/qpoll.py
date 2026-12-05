import subprocess
print(subprocess.run("date -u +%T; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader; tail -c 600 /content/qtest.log; echo; tail -2 /content/post4.log; tail -3 /content/rerun5.log; ls /content/concepts", shell=True, capture_output=True, text=True, errors="replace").stdout)
