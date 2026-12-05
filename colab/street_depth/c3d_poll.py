import subprocess
print(subprocess.run("tail -n 8 /content/c3d/videos.log; ls -la /content/dl/c3d.zip 2>/dev/null; nvidia-smi --query-gpu=memory.used --format=csv,noheader", shell=True, capture_output=True, text=True).stdout)
