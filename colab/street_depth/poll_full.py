import subprocess
print(subprocess.run("date -u +%H:%M:%S; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader; grep -v -E 'Warning|warn|HF_TOKEN|Loading weights|LOAD REPORT|Key |---|UNEXPECTED|MISSING|Notes:|can be ignored|newly initialized|model.pixel|rf-detr-large|^ *\||^$' /content/full.log | tail -n 30", shell=True, capture_output=True, text=True).stdout)
