# Colab cell: start the v5 (moving-only removal) chain; it waits for the v4 chain itself. Log /content/rerun5.log
import subprocess
subprocess.Popen("nohup bash /content/rerun_v5.sh > /content/rerun5.log 2>&1 &", shell=True)
print("started rerun_v5")
