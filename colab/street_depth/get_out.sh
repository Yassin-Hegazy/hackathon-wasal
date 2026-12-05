#!/bin/bash
# Download one clip's GPU outputs: wsl -- bash get_out.sh F [tag]
C=/root/.local/bin/colab
TAG=${2:-full}
L=/mnt/c/Users/pc/Documents/_PersonalProjects/hackathon/colab/out/$TAG/$1
mkdir -p $L
for f in meta.json depthpro2.npz moge2.npz seg.npz det.npz; do
  $C download -s wasl /content/out/$TAG/$1/$f $L/$f 2>&1 | grep -v -i keyring | tail -1
done
ls -la $L
