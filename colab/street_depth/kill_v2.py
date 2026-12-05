import subprocess
print(subprocess.run("pkill -f '[f]ull4d_v2'; pkill -f '[g]s_train_v2'; pkill -f '[d]ifix_fix'; sleep 3; ps aux | grep -E '[g]s_train|[d]ifix_fix' | wc -l; nvidia-smi --query-gpu=memory.used --format=csv,noheader", shell=True, capture_output=True, text=True).stdout)
