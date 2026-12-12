#!/usr/bin/env python3
"""Copy a GGUF model without some of its transformer blocks.

    python3 eval/light8b/drop_layers.py in.gguf out.gguf --drop 20-27

Blocks are numbered from 0; `--drop` takes single numbers and inclusive ranges separated by commas. The blocks
that stay are renumbered and `<arch>.block_count` is lowered. Needs the `gguf` Python package (llama.cpp gguf-py).
"""

import argparse
import re

import gguf

BLOCK = re.compile(r"^blk\.(\d+)\.(.*)$")


def parse_drop(text):
    drop = set()
    for part in text.split(","):
        first, _, last = part.partition("-")
        drop.update(range(int(first), int(last or first) + 1))
    return drop


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input")
    parser.add_argument("output")
    parser.add_argument("--drop", required=True)
    args = parser.parse_args()
    drop = parse_drop(args.drop)

    reader = gguf.GGUFReader(args.input, "r")
    arch = reader.get_field(gguf.Keys.General.ARCHITECTURE).contents()
    count_key = f"{arch}.block_count"
    blocks = reader.get_field(count_key).contents()
    kept = [index for index in range(blocks) if index not in drop]
    renumbered = {old: new for new, old in enumerate(kept)}

    writer = gguf.GGUFWriter(args.output, arch=arch, endianess=reader.endianess)
    for field in reader.fields.values():
        if field.name == gguf.Keys.General.ARCHITECTURE or field.name.startswith("GGUF."):
            continue
        kind = field.types[0]
        sub = field.types[-1] if kind == gguf.GGUFValueType.ARRAY else None
        value = len(kept) if field.name == count_key else field.contents()
        writer.add_key_value(field.name, value, kind, sub_type=sub)

    tensors = []
    for tensor in reader.tensors:
        match = BLOCK.match(tensor.name)
        if match and int(match.group(1)) not in renumbered:
            continue
        name = f"blk.{renumbered[int(match.group(1))]}.{match.group(2)}" if match else tensor.name
        tensors.append(tensor)
        writer.add_tensor_info(name, tensor.data.shape, tensor.data.dtype, tensor.data.nbytes, tensor.tensor_type)
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_ti_data_to_file()
    for tensor in tensors:
        writer.write_tensor_data(tensor.data, tensor_endianess=reader.endianess)
    writer.close()
    print(f"{args.output}: kept {len(kept)} of {blocks} blocks, dropped {sorted(drop)}")


if __name__ == "__main__":
    main()
