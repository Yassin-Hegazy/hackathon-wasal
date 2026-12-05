import subprocess
print(subprocess.run("date -u +%T; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader; echo == rerun; cat /content/rerun.log | cut -c1-300 | tail -n 25; "
  "echo == setup; grep -E 'rc|OK|DONE' /content/setup4d.log | tail -n 6; echo == gs4; grep -E 'GS4|psnr|PSNR|Error|error' /content/gs4.log 2>/dev/null | tail -n 3 | cut -c1-200; ls -la /content/dl",
  shell=True, capture_output=True, text=True, errors="replace").stdout)
