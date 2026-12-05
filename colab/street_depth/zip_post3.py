import subprocess
print(subprocess.run("cd /content/out4d && rm -f /content/post3.zip && zip -q /content/post3.zip F_v2/gs3/renders/raised_difix.mp4 F_v2/gs3/renders/high_difix.mp4 F_v2/gs3/params.pt F_v2/gs3/train.json && ls -la /content/post3.zip", shell=True, capture_output=True, text=True).stdout)
