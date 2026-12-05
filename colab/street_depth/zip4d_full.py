import subprocess, sys
tag = "F_full"
print(subprocess.run(f"cd /content/out4d && zip -qr /content/{tag}_view.zip {tag}/gs/renders {tag}/gs/renders/trainview_*.png && ls -la /content/{tag}_view.zip && unzip -l /content/{tag}_view.zip | tail -8", shell=True, capture_output=True, text=True).stdout)
