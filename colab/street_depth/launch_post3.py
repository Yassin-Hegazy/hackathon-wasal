# Colab cell: start the v2 DA3 + splat pipeline in the background
import subprocess
subprocess.Popen("nohup bash /content/post3.sh > /content/post3_run.log 2>&1 &", shell=True)
print("started post3")
