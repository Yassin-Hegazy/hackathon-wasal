# Colab cell: start post4 chain in the background
import subprocess
subprocess.Popen("nohup bash /content/post4.sh > /content/post4_chain.log 2>&1 &", shell=True)
print("started post4")
