# Colab cell: start qwen concepts chain in the background
import subprocess
subprocess.Popen("nohup bash /content/qwen.sh > /content/qwen.log 2>&1 &", shell=True)
print("started qwen")
