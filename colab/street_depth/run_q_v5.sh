#!/bin/bash
# Concept edits again (fixed NF4: sensitive layers kept in bf16), then the v5 splat chain. Log /content/rerun5.log
cd /content
log() { echo "$(date -u +%T) $*"; }
until grep -q 'ALL EXIT' /content/rerun.log 2>/dev/null; do sleep 10; done
mkdir -p /content/concepts2 && cp -r /content/concepts/src /content/concepts/prompts.json /content/concepts2/
log "qwen start"
python /content/qwen_edit.py /content/concepts2 --seeds 7,11 > /content/qwen2.log 2>&1
tail -4 /content/qwen2.log
(cd /content/concepts2 && zip -q /content/dl/concepts2.zip *.png run.json)
log "STAGE concepts2 DONE"
bash /content/rerun_v5.sh
