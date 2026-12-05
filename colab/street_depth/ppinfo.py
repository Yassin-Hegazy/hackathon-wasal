import subprocess
print(subprocess.run("cat /content/inp/F/meta.json | head -c 400; ls /content/inp/F/pp/frames/frames | head -2; ls /content/inp/F/pp/frames/frames | wc -l; python -c \"from PIL import Image;print(Image.open('/content/inp/F/pp/frames/frames/0000.png').size)\"; ls /content/clips", shell=True, capture_output=True, text=True))
