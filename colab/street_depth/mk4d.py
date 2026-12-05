import os
for d in ("/content/clips", "/content/masks/F", "/content/masks/B", "/content/out4d"):
    os.makedirs(d, exist_ok=True)
print("dirs ok")
