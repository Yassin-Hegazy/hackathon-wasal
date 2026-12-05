import subprocess
subprocess.Popen("nohup python /content/vm_setup.py > /content/setup.log 2>&1 &", shell=True)
print("launched setup")
