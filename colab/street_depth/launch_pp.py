import subprocess
subprocess.Popen("nohup bash /content/inpaint_run.sh > /content/pp.log 2>&1 &", shell=True)
print("started propainter")
