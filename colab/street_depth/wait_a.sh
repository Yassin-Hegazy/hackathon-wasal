export MSYS_NO_PATHCONV=1; D=/mnt/c/Users/pc/Documents/_PersonalProjects/hackathon/colab/street_depth
for i in $(seq 1 30); do
  timeout 100 wsl -- bash $D/c.sh exec $D/qa_exists.py 5 2>&1 | grep -q HAVE_A && break; sleep 45; done
mkdir -p /c/Users/pc/Documents/_PersonalProjects/hackathon/colab/out4d/v4/concepts2
timeout 300 wsl -- /root/.local/bin/colab download -s wasl /content/concepts2/A_s7.png /mnt/c/Users/pc/Documents/_PersonalProjects/hackathon/colab/out4d/v4/concepts2/A_s7.png 2>&1 | grep -v -i keyring | tail -1
