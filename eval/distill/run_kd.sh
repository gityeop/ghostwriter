#!/bin/bash
# Train a distilled LoRA under the memory rules, then fuse and write GGUF (Q4_K_M, and Q8_0 with QUANTS).
#   bash eval/distill/run_kd.sh <teacher.jsonl> <name> [train_kd.py flags...]
# Waits for 25% free memory, stops below 10%, MLX capped at 11 GB inside train_kd.py.
# Output: ~/gw-ft/runs/<name>/{adapters,train.json,train.log,memory.log}, ~/gw-ft/models/<name>-<quant>.gguf
set -uo pipefail
DATA="$1"; NAME="$2"; shift 2
OLD="$HOME/Documents/ChatGPT/한녕/korean-autocomplete/work"
PY="${PY:-$OLD/venv/bin/python}"; HERE="$(cd "$(dirname "$0")" && pwd)"
RUN="$HOME/gw-ft/runs/$NAME"; mkdir -p "$RUN"
free_pct() { memory_pressure | awk -F': ' '/free percentage/ {gsub("%","",$2); print $2}'; }
until [ "$(free_pct)" -ge 25 ]; do echo "waiting: free $(free_pct)%" >> "$RUN/memory.log"; sleep 180; done
echo "start free $(free_pct)%" > "$RUN/memory.log"
"$PY" "$HERE/train_kd.py" "$DATA" "$RUN" --model "$HOME/gw-ft/train-hf" "$@" > "$RUN/train.log" 2>&1 &
job=$!
low=100
while kill -0 $job 2>/dev/null; do
  f=$(free_pct); [ "$f" -lt "$low" ] && low=$f
  if [ "$f" -lt 10 ]; then echo "stopped: free $f%" >> "$RUN/memory.log"; kill $job; exit 3; fi
  sleep 30
done
wait $job || { echo "training failed"; tail -5 "$RUN/train.log"; exit 1; }
echo "lowest free ${low}%" >> "$RUN/memory.log"
for q in ${QUANTS:-Q4_K_M}; do bash "$HERE/../finetune/export.sh" "$NAME" "$q" > /dev/null || exit 1; done
python3 -c "import json;d=json.load(open('$RUN/train.json'));print(json.dumps({k:d[k] for k in ('rows','valid','train_seconds','peak_mem_gb')}))"
cat "$RUN/memory.log"
