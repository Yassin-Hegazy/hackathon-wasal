import subprocess
subprocess.Popen("cd /content && nohup python /content/qwen_edit.py /content/concepts --only A --seeds 7 --steps 30 --tag _t1 > /content/qtest.log 2>&1 &", shell=True)
print(subprocess.run("nvidia-smi --query-gpu=memory.used --format=csv; tail -3 /content/post4.log", shell=True, capture_output=True, text=True).stdout)
