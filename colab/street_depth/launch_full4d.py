import subprocess
subprocess.Popen("nohup bash /content/full4d.sh > /content/full4d.log 2>&1 &", shell=True)
print("started da3_smoke")
