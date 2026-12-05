import subprocess
subprocess.Popen("nohup bash /content/gs_only.sh > /content/full4d.log 2>&1 &", shell=True)
print("started da3_smoke")
