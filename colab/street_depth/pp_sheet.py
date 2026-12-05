# Colab cell: ProPainter QA. 6 frames as (original | mask overlay | inpainted) rows, plus a side-by-side mp4, zipped.
import glob, subprocess
import numpy as np
from PIL import Image
R = "/content/inp/F"
fr = sorted(glob.glob(f"{R}/frames/*.png"))
pp = sorted(glob.glob(f"{R}/pp/frames/frames/*.png"))
print(len(fr), len(pp))
pick = np.linspace(10, len(fr) - 10, 6).astype(int)
rows = []
for k in pick:
    a = np.asarray(Image.open(fr[k]).convert("RGB"))
    m = np.asarray(Image.open(f"{R}/masks/{k:05d}.png")) > 127
    b = np.asarray(Image.open(pp[k]).convert("RGB").resize((a.shape[1], a.shape[0])))
    ov = a.copy(); ov[m] = (0.5 * ov[m] + 0.5 * np.array([255, 0, 0])).astype(np.uint8)
    rows.append(np.concatenate([a, ov, b], 1))
sheet = np.concatenate(rows, 0)
Image.fromarray(sheet).resize((sheet.shape[1] // 2, sheet.shape[0] // 2)).save("/content/pp_sheet.jpg", quality=88)
cmd = (f"ffmpeg -y -loglevel error -framerate 10 -i {R}/frames/%05d.png -framerate 10 -i {R}/pp/frames/frames/%04d.png "
       f"-filter_complex '[0:v][1:v]hstack=inputs=2,scale=1440:-2' -c:v libx264 -crf 24 -pix_fmt yuv420p /content/pp_side.mp4")
print(subprocess.run(cmd, shell=True, capture_output=True, text=True).stderr[-800:])
print(subprocess.run("ls /content/inp/F/pp/frames/frames | head -3; ls -la /content/pp_sheet.jpg /content/pp_side.mp4", shell=True, capture_output=True, text=True).stdout)
