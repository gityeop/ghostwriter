#!/bin/bash
# Fuse a trained run's adapters again and write another quantization, without training.
#   bash eval/finetune/export.sh <name> <quant, e.g. Q8_0>   ->  $WORK/models/<name>-<quant>.gguf
set -euo pipefail
NAME="$1"; QUANT="$2"
WORK="${WORK:-$HOME/gw-ft}"
OLD="$HOME/Documents/ChatGPT/한녕/korean-autocomplete/work"
VENV="${VENV:-$OLD/venv}"; BASE="${BASE:-$OLD/base-hf}"; LLAMA="${LLAMA:-$OLD/llama.cpp}"
source "$VENV/bin/activate"
RUN="$WORK/runs/$NAME"
rm -rf "$RUN/fused"
mlx_lm.fuse --model "$WORK/train-hf" --adapter-path "$RUN/adapters" --save-path "$RUN/fused" > "$RUN/export.log" 2>&1
cp "$BASE/tokenizer_config.json" "$RUN/fused/tokenizer_config.json"
python3 "$LLAMA/convert_hf_to_gguf.py" "$RUN/fused" --outtype f16 --outfile "$RUN/f16.gguf" >> "$RUN/export.log" 2>&1
llama-quantize "$RUN/f16.gguf" "$WORK/models/$NAME-$QUANT.gguf" "$QUANT" >> "$RUN/export.log" 2>&1
rm -rf "$RUN/f16.gguf" "$RUN/fused"
ls -l "$WORK/models/$NAME-$QUANT.gguf"
