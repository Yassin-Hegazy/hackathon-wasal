import subprocess
print(subprocess.run("date -u; nvidia-smi --query-gpu=name,memory.used,utilization.gpu --format=csv,noheader; ps aux | grep -E 'vm_setup|vm_run|pip' | grep -v grep | cut -c1-150; for f in /content/*.log; do echo == $f; tail -n 25 $f; done; ls -la /content/clips /content/out 2>/dev/null | head -20", shell=True, capture_output=True, text=True).stdout)
