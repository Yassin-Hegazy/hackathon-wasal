C=/root/.local/bin/colab
L=/mnt/c/Users/pc/AppData/Local/Temp/claude/s/645372997842/scratchpad/smoke/F
mkdir -p $L
for f in depthpro2.npz moge2.npz seg.npz meta.json; do $C download -s wasl /content/out/smoke/F/$f $L/$f 2>&1 | grep -v -i keyring | tail -1; done
