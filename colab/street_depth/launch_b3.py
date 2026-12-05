import subprocess
subprocess.Popen("nohup bash /content/run_b3.sh > /content/b3.log 2>&1 &", shell=True)
print("started run_b3")
