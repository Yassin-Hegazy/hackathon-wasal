import subprocess, time
# kills first, in their own shell (a pattern must never match the shell that starts the new chain)
subprocess.run(["pkill", "-f", "[g]s_train_v4.py"]); subprocess.run(["pkill", "-f", "[d]a3_run.py"])
time.sleep(5)
subprocess.run("rm -rf /content/out4d/F_v5 /content/dl/pp5_sheet.jpg /content/dl/pp5_side.mp4; mv /content/rerun5.log /content/rerun5_try1.log", shell=True)
subprocess.Popen("nohup bash /content/rerun_v5.sh > /content/rerun5.log 2>&1 &", shell=True)
time.sleep(4)
print(subprocess.run("ps aux | grep -E 'rerun_v5|run_b3|inpaint_prep|gs_train' | grep -v grep | cut -c1-150; nvidia-smi --query-gpu=memory.used --format=csv,noheader; cat /content/rerun5.log",
                     shell=True, capture_output=True, text=True, errors="replace").stdout)
