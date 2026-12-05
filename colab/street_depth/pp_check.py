import subprocess
print(subprocess.run("sed -n 180,232p /content/ProPainter/inference_propainter.py", shell=True, capture_output=True, text=True).stdout)
