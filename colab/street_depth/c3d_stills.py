import subprocess, os
os.makedirs("/content/c3d", exist_ok=True)
for a, b in (("/content/out4d/F_v5/gs4/splat.ply", "splat.ply"), ("/content/out4d/F_v5/da3_pred.npz", "da3_pred.npz"),
             ("/content/out4d/F_v5/run.json", "run.json")):
    if not os.path.exists(f"/content/c3d/{b}"):
        os.symlink(a, f"/content/c3d/{b}")
r = subprocess.run("cd /content/c3d && PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True timeout 900 python concept3d.py --root /content/c3d --stills-only "
                   + open("/content/c3d/args.txt").read().strip() + " && cd out && zip -qr /content/dl/c3d_stills.zip stills concept3d.json",
                   shell=True, capture_output=True, text=True)
print(r.stdout[-2500:], r.stderr[-2500:])
