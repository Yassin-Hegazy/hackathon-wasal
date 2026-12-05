import subprocess
print(subprocess.run("date -u +%T; grep -v -E 'ALSA|warn|Warn' /content/post3.log | tail -6; for d in /content/out4d/F_v2/gs3/renders/*_difix; do echo $d $(ls $d | wc -l); done; cat /content/post3_run.log", shell=True, capture_output=True, text=True).stdout)
