# Colab cell: start the v2 DA3 + splat pipeline in the background
import subprocess
subprocess.Popen("nohup bash /content/full4d_v2.sh > /content/full4d.log 2>&1 &", shell=True)
print("started full4d_v2")
