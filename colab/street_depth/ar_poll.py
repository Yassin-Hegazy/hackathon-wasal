import subprocess
print(subprocess.run("tail -n 6 /content/c3d/ar.log", shell=True, capture_output=True, text=True).stdout)
