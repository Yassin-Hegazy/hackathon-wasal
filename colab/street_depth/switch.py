import subprocess
cmd = """
pkill -f '[r]erun_v5.sh'
nohup bash /content/run_q_v5.sh > /content/rerun5.log 2>&1 &
sleep 1
pkill -f '[g]s_train_v4.py --tag F_v4 --render-only'
pkill -f '[d]ifix_fix.py'
sleep 8
nvidia-smi --query-gpu=memory.used --format=csv,noheader
ps aux | grep -E '[r]erun|[q]wen|[g]s_train|[d]ifix' | cut -c1-160
tail -4 /content/rerun.log
"""
print(subprocess.run(cmd, shell=True, capture_output=True, text=True, errors="replace").stdout)
