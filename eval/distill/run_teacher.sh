#!/bin/bash
# Label contexts with the 8B under the memory rules: start at 25% free memory or more, stop below 10%.
#   bash eval/distill/run_teacher.sh <contexts.jsonl> <out.jsonl>     (resumable)
set -uo pipefail
CTX="$1"; OUT="$2"
OLD="$HOME/Documents/ChatGPT/한녕/korean-autocomplete/work"
MODEL="${TEACHER:-$OLD/r3-models/kanana-1.5-8b-base.Q4_K_M.gguf}"
PY="${PY:-$OLD/venv/bin/python}"; HERE="$(cd "$(dirname "$0")" && pwd)"
LOG="$OUT.memory.log"
free_pct() { memory_pressure | awk -F': ' '/free percentage/ {gsub("%","",$2); print $2}'; }
until [ "$(free_pct)" -ge 25 ]; do echo "waiting: free $(free_pct)%" >> "$LOG"; sleep 180; done
echo "start free $(free_pct)% $(date +%T)" >> "$LOG"
llama-server -m "$MODEL" -c 4096 -np 4 -ngl 99 --port 8097 > "$OUT.server.log" 2>&1 &
srv=$!
trap 'kill $srv 2>/dev/null' EXIT
for i in $(seq 90); do curl -s localhost:8097/health | grep -q ok && break; sleep 2; done
"$PY" "$HERE/teacher.py" "$CTX" "$OUT" --tokenizer "$HOME/gw-ft/train-hf" > "$OUT.run.log" 2>&1 &
job=$!
low=100
while kill -0 $job 2>/dev/null; do
  f=$(free_pct); [ "$f" -lt "$low" ] && low=$f
  if [ "$f" -lt 10 ]; then echo "stopped: free $f% $(date +%T)" >> "$LOG"; kill $job; exit 3; fi
  sleep 30
done
wait $job; code=$?
echo "lowest free ${low}% $(date +%T)" >> "$LOG"
exit $code
