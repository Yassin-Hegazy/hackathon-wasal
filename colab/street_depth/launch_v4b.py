# Colab cell: stop the round-1 v4 chain, start round 2 (shadow-aware masks)
import subprocess
print(subprocess.run("pkill -f '[v]4.sh'; pkill -f '[g]s_train_v4'; sleep 2; ps aux | grep -E '[v]4.sh|[g]s_train_v4|[d]a3_run' | wc -l; "
                     "mv /content/da3_v4.log /content/da3_v4_r1.log 2>/dev/null; rm -f /content/gs4.log", shell=True, capture_output=True, text=True).stdout)
subprocess.Popen("nohup bash /content/v4b.sh > /content/v4.log 2>&1 &", shell=True)
print("started v4b")
