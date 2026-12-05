import subprocess
subprocess.Popen("cd /content && nohup python vm_run.py --clips F --max-frames 32 --max-w 1280 --precision fp16 --tag smoke > /content/smoke.log 2>&1 &", shell=True)
print("launched smoke")
