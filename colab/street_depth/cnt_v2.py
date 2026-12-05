import subprocess
print(subprocess.run("date -u +%T; for d in /content/out4d/F_v2/gs2/renders/*_difix; do echo $d $(ls $d | wc -l); done; ps aux | grep -c '[d]ifix_fix'; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader", shell=True, capture_output=True, text=True).stdout)
