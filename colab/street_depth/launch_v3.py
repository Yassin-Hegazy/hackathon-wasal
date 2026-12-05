# Colab cell: start the v2 DA3 + splat pipeline in the background
import subprocess
subprocess.Popen("nohup bash /content/v3.sh > /content/v3.log 2>&1 &", shell=True)
print("started v3")
