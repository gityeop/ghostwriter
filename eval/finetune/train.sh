#!/bin/bash
# LoRA-tune Kanana 1.5 2.1B base with mlx-lm on data from build_data.py, fuse, and convert to GGUF Q4_K_M.
#   bash eval/finetune/train.sh <data dir> <name>
# Settings by environment: ITERS (1000), LR (5e-5), RANK (8), SCALE (20), LAYERS (16), BATCH (4), ACCUM (2),
# MEM_GB (11), QUANT (Q4_K_M)
# Paths: WORK (~/gw-ft), VENV (a venv with mlx-lm<0.32, transformers==4.57.6, gguf, sentencepiece),
#        BASE (the Hugging Face checkout of kakaocorp/kanana-1.5-2.1b-base), LLAMA (a llama.cpp checkout for
#        convert_hf_to_gguf.py). llama-quantize comes from Homebrew's llama.cpp.
# Output: $WORK/models/<name>-$QUANT.gguf, $WORK/runs/<name>/{adapters,train.log,timing.json}
set -euo pipefail
DATA="$(cd "$1" && pwd)"; NAME="$2"
WORK="${WORK:-$HOME/gw-ft}"
OLD="$HOME/Documents/ChatGPT/한녕/korean-autocomplete/work"
VENV="${VENV:-$OLD/venv}"; BASE="${BASE:-$OLD/base-hf}"; LLAMA="${LLAMA:-$OLD/llama.cpp}"
ITERS="${ITERS:-1000}"; LR="${LR:-5e-5}"; RANK="${RANK:-8}"; SCALE="${SCALE:-20}"; LAYERS="${LAYERS:-16}"
BATCH="${BATCH:-4}"; QUANT="${QUANT:-Q4_K_M}"
source "$VENV/bin/activate"
RUN="$WORK/runs/$NAME"; mkdir -p "$RUN" "$WORK/models"

# The completions format always goes through a chat template; autocomplete is plain continuation, so the
# training copy of the model gets a template that only joins BOS, the prompt and the completion.
TRAIN_HF="$WORK/train-hf"
if [ ! -d "$TRAIN_HF" ]; then
  mkdir -p "$TRAIN_HF"
  for f in "$BASE"/*; do [ "$(basename "$f")" = tokenizer_config.json ] || ln -s "$f" "$TRAIN_HF/"; done
  python3 - "$BASE" "$TRAIN_HF" <<'PY'
import json, sys
c = json.load(open(sys.argv[1] + "/tokenizer_config.json"))
c["chat_template"] = ("{{ bos_token }}{%- if messages is mapping -%}{{ messages['content'] }}"
    "{%- else -%}{%- for m in messages -%}{{ m['content'] }}{%- endfor -%}{%- endif -%}")
json.dump(c, open(sys.argv[2] + "/tokenizer_config.json", "w"), ensure_ascii=False, indent=1)
PY
fi

cat > "$RUN/config.yaml" <<YAML
lora_parameters:
  rank: $RANK
  scale: $SCALE
  dropout: 0.0
YAML

# Memory: wait until at least 25% of memory is free, cap MLX at MEM_GB (11) with gradient checkpointing, and
# stop if free memory falls below 10% while training. Readings go to $RUN/memory.log.
free_pct() { memory_pressure | awk -F': ' '/free percentage/ {gsub("%","",$2); print $2}'; }
until [ "$(free_pct)" -ge 25 ]; do echo "waiting: free $(free_pct)%" >> "$RUN/memory.log"; sleep 180; done
echo "start free $(free_pct)%" >> "$RUN/memory.log"
start=$(date +%s)
python3 - "$TRAIN_HF" "$DATA" "$RUN" "$ITERS" "$BATCH" "$LAYERS" "$LR" "${MEM_GB:-11}" "${ACCUM:-2}" > "$RUN/train.log" 2>&1 <<'PY' &
import sys
import mlx.core as mx
model, data, run, iters, batch, layers, lr, mem, accum = sys.argv[1:]
mx.set_memory_limit(int(float(mem) * 2**30))
mx.set_cache_limit(2 * 2**30)
from functools import partial
import mlx.nn as nn
from mlx_lm import lora
from mlx_lm.tuner import trainer

# mlx-lm 0.29's default_loss masks steps <= length, which also trains the first padding token (id 0, "!" in
# Kanana's vocabulary) after every example: the tuned model then ends every suggestion with "!!!". Mask < length.
def loss(model, batch, lengths):
    inputs, targets = batch[:, :-1], batch[:, 1:]
    logits = model(inputs)
    steps = mx.arange(1, targets.shape[1] + 1)
    mask = mx.logical_and(steps >= lengths[:, 0:1], steps < lengths[:, 1:])
    ce = nn.losses.cross_entropy(logits, targets) * mask
    ntoks = mask.sum()
    return ce.astype(mx.float32).sum() / ntoks, ntoks

lora.train = partial(trainer.train, loss=loss)
lora.evaluate = partial(trainer.evaluate, loss=loss)
sys.argv = ["mlx_lm.lora", "--model", model, "--train", "--data", data, "--mask-prompt", "-c", run + "/config.yaml",
            "--iters", iters, "--batch-size", batch, "--num-layers", layers, "--learning-rate", lr,
            "--grad-checkpoint", "--grad-accumulation-steps", accum,
            "--steps-per-eval", "500", "--val-batches", "20", "--save-every", "100000",
            "--adapter-path", run + "/adapters", "--max-seq-length", "640"]
lora.main()
PY
pid=$!
low=100
while kill -0 $pid 2>/dev/null; do
  f=$(free_pct); [ "$f" -lt "$low" ] && low=$f
  if [ "$f" -lt 10 ]; then echo "stopped: free $f%" >> "$RUN/memory.log"; kill $pid; wait $pid; exit 3; fi
  sleep 30
done
wait $pid
echo "lowest free ${low}%" >> "$RUN/memory.log"
trained=$(date +%s)
rm -rf "$RUN/fused"
mlx_lm.fuse --model "$TRAIN_HF" --adapter-path "$RUN/adapters" --save-path "$RUN/fused" >> "$RUN/train.log" 2>&1
# fuse copies the training chat template; the GGUF keeps the base model's tokenizer config
cp "$BASE/tokenizer_config.json" "$RUN/fused/tokenizer_config.json"
python3 "$LLAMA/convert_hf_to_gguf.py" "$RUN/fused" --outtype f16 --outfile "$RUN/f16.gguf" >> "$RUN/train.log" 2>&1
llama-quantize "$RUN/f16.gguf" "$WORK/models/$NAME-$QUANT.gguf" "$QUANT" >> "$RUN/train.log" 2>&1
rm -rf "$RUN/f16.gguf" "$RUN/fused"
done_at=$(date +%s)
python3 - "$RUN" "$WORK/models/$NAME-$QUANT.gguf" $((trained - start)) $((done_at - trained)) <<'PY'
import json, os, re, sys
run, model, train_s, convert_s = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
log = open(run + "/train.log", errors="replace").read()
val = re.findall(r"Iter (\d+): Val loss ([\d.]+)", log)
peak = re.findall(r"Peak mem ([\d.]+) GB", log)
info = {"peak_mem_gb": max(map(float, peak)) if peak else None, "memory": open(run + "/memory.log").read().split("\n"),
        "train_seconds": train_s, "convert_seconds": convert_s, "model_bytes": os.path.getsize(model),
        "val_loss": {k: float(v) for k, v in val}}
json.dump(info, open(run + "/timing.json", "w"), indent=1)
print(json.dumps(info))
PY
