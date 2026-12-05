import subprocess
open("/content/c3d/run_ar.sh", "w").write(
    "cd /content/c3d && python concept3d.py --root /content/c3d --ar\n"
    "cd /content/c3d/out && zip -qr /content/dl/c3d_ar.zip concept_ar.mp4 concept_ar.json stills/ar_* && echo ZIPPED\n")
subprocess.Popen(["bash", "/content/c3d/run_ar.sh"], stdout=open("/content/c3d/ar.log", "w"), stderr=subprocess.STDOUT,
                 stdin=subprocess.DEVNULL, start_new_session=True)
print("started AR")
