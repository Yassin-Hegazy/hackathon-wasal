import subprocess
open("/content/c3d/run_videos.sh", "w").write(
    "cd /content/c3d && PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True python concept3d.py --root /content/c3d\n"
    "cd /content/c3d/out && zip -qr /content/dl/c3d.zip concept_*.mp4 stills concept3d.json && echo ZIPPED\n")
subprocess.Popen(["bash", "/content/c3d/run_videos.sh"], stdout=open("/content/c3d/videos.log", "w"),
                 stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
print("started c3d videos")
