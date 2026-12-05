# Colab cell: start the whole car-free chain on a fresh VM (rerun_all.sh), log /content/rerun.log
import subprocess
subprocess.Popen("nohup bash /content/rerun_all.sh > /content/rerun.log 2>&1 &", shell=True)
print("started rerun_all")
