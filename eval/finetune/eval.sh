#!/bin/bash
# Run the golden set on a tuned model, only with enough free memory.
#   bash eval/finetune/eval.sh <name> <model.gguf> [golden.py run flags, e.g. --public-only or --split holdout]
# Waits until 25% of memory is free, stops the run if free memory falls below 10%, and appends the readings to
# eval/golden/results/<name>.memory.log. Prints golden.py's last line (the JSON summary).
set -uo pipefail
NAME="$1"; MODEL="$2"; shift 2
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LOG="$ROOT/eval/golden/results/$NAME.memory.log"
free_pct() { memory_pressure | awk -F': ' '/free percentage/ {gsub("%","",$2); print $2}'; }
until [ "$(free_pct)" -ge 25 ]; do echo "waiting: free $(free_pct)%" >> "$LOG"; sleep 180; done
echo "start free $(free_pct)%" > "$LOG"
python3 "$ROOT/eval/scripts/golden.py" run "$NAME" --model "$MODEL" "$@" > "$ROOT/eval/golden/results/.$NAME.out" 2> "$ROOT/eval/golden/results/.$NAME.err" &
pid=$!
low=100
while kill -0 $pid 2>/dev/null; do
  f=$(free_pct); [ "$f" -lt "$low" ] && low=$f
  if [ "$f" -lt 10 ]; then echo "stopped: free $f%" >> "$LOG"; pkill -P $pid; kill $pid; exit 3; fi
  sleep 20
done
wait $pid; code=$?
echo "lowest free ${low}%" >> "$LOG"
tail -1 "$ROOT/eval/golden/results/.$NAME.out"
exit $code
