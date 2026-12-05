import subprocess, sys
r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "supervision==0.26.1"], capture_output=True, text=True)
print("pip rc", r.returncode, r.stderr[-800:])
r = subprocess.run([sys.executable, "-c", "import supervision as sv, rfdetr; print(sv.__version__, hasattr(sv,'ByteTrack'))"], capture_output=True, text=True)
print(r.stdout, r.stderr[-1500:])
