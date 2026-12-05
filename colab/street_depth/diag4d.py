# Colab cell: DA3 smoke log head + gsplat build state
import subprocess
sh = lambda c: print(subprocess.run(c, shell=True, capture_output=True, text=True).stdout[-4000:])
sh("grep -v -i 'warn' /content/da3.log | head -30")
sh("ls -la /content/out4d/smoke_F/ /content/out4d/smoke_F/exports 2>/dev/null | head -30")
sh("tail -n 6 /content/setup4d.log; tail -n 3 /content/pip_gsplat.log; ps aux | grep -c '[n]vcc'")
sh("nvidia-smi --query-gpu=memory.used --format=csv,noheader")
