import subprocess, sys
tag = "smoke_F"
print(subprocess.run(f"cd /content/out4d && zip -qr /content/{tag}_view.zip {tag}/gs_video {tag}/scene.jpg {tag}/depth_vis/0010.jpg {tag}/run.json {tag}/da3_pred.npz {tag}/gs_ply && ls -la /content/{tag}_view.zip && unzip -l /content/{tag}_view.zip | tail -8", shell=True, capture_output=True, text=True).stdout)
