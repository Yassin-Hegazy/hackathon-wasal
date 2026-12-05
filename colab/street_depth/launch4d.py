# Colab cell: start a shell script in the background (nohup) and return at once. Edit SCRIPT/LOG per use.
import subprocess
SCRIPT, LOG = "/content/vm_setup4d.sh", "/content/setup4d.log"
subprocess.Popen(f"nohup bash {SCRIPT} > {LOG} 2>&1 &", shell=True)
print("started", SCRIPT, "->", LOG)
