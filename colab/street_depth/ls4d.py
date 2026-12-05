import subprocess
print(subprocess.run("ls -la /content/out4d/smoke_F/gs_video /content/out4d/smoke_F/gs_ply /content/out4d/smoke_F/depth_vis | head -20", shell=True, capture_output=True, text=True).stdout)
