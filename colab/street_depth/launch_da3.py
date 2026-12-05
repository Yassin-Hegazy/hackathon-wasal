import subprocess
subprocess.Popen("nohup bash /content/da3_smoke.sh > /content/da3.log 2>&1 &", shell=True)
print("started da3_smoke")
