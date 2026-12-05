import subprocess
print(subprocess.run("pkill -f '[v]3.sh'; pkill -f '[g]s_train_v3'; pkill -f '[d]ifix_fix'; sleep 3; ps aux | grep -E '[g]s_train' | wc -l; nvidia-smi --query-gpu=memory.used --format=csv,noheader; grep GS3 /content/gs3.log | tail -2", shell=True, capture_output=True, text=True).stdout)
