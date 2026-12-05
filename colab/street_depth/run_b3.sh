#!/bin/bash
# After the v5 chain: concept B again with the fixed prompt (no invented viaduct; people move onto the sidewalk; cars stay).
cd /content
until grep -q 'ALL EXIT V5' /content/rerun5.log 2>/dev/null; do sleep 15; done
mkdir -p /content/concepts3 && cp -r /content/concepts/src /content/concepts3/ && cp /content/prompts_v2.json /content/concepts3/prompts.json
python /content/qwen_edit.py /content/concepts3 --only B --seeds 7,11,23 > /content/qwen3.log 2>&1
(cd /content/concepts3 && zip -q /content/dl/concepts3.zip *.png run.json)
echo "$(date -u +%T) STAGE concepts3 DONE" >> /content/rerun5.log
echo "$(date -u +%T) ALL EXIT B3" >> /content/rerun5.log
