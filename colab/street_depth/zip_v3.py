# Colab cell: zip v2 videos, stills, train.json, plus difix round samples
import subprocess
t = "F_v2/gs3"
print(subprocess.run(f"cd /content/out4d && rm -f /content/v3_view.zip && zip -qr /content/v3_view.zip {t}/renders/*.mp4 {t}/stills {t}/train.json "
                     f"$(ls {t}/difix_r1/in/*_1.png | head -3) $(ls {t}/difix_r1/out/*_1.png | head -3) {t}/splat.ply && ls -la /content/v3_view.zip "
                     f"&& unzip -l /content/v3_view.zip | tail -40", shell=True, capture_output=True, text=True).stdout[-5000:])
