import subprocess
subprocess.Popen("cd /content && nohup python vm_run.py --clips F,H,B --max-w 1280 --precision fp16 --tag full > /content/full.log 2>&1 &", shell=True)
print("launched full")
