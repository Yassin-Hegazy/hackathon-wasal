import subprocess, sys
r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "supervision==0.32.3"], capture_output=True, text=True)
print("pip rc", r.returncode, r.stderr[-400:])
