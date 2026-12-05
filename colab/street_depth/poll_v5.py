import subprocess
cmd = r"""date -u +%T; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader
echo == v4; grep -E 'STAGE|EXIT|FAIL' /content/rerun.log | cut -c1-200
echo == v5; grep -v -E 'it/s|s/it' /content/rerun5.log 2>/dev/null | cut -c1-300 | tail -n 20
echo == qwen; grep -E '^[ABC] |loaded|Error|DONE' /content/qwen2.log 2>/dev/null | tail -n 8
echo == gs5; grep -E 'GS4|psnr|Error|error' /content/gs5.log 2>/dev/null | tail -n 3 | cut -c1-200
ls /content/dl"""
print(subprocess.run(cmd, shell=True, capture_output=True, text=True, errors="replace").stdout)
