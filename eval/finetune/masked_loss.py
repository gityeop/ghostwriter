"""Loss for mlx-lm LoRA training that counts only completion tokens.

mlx-lm 0.29's tuner.trainer.default_loss masks `steps <= length`. Targets are batch[:, 1:], so step == length is
the first padding position after the example: every example also trains padding (id 0, "!" in Kanana's Llama 3
vocabulary) as its next token. This mask uses `steps < length`: from the first completion token (offset) to the
last real token, nothing else.
"""

import mlx.core as mx
import mlx.nn as nn


def completion_mask(lengths, width):
    steps = mx.arange(1, width + 1)
    return mx.logical_and(steps >= lengths[:, 0:1], steps < lengths[:, 1:])


def stock_mask(lengths, width):
    steps = mx.arange(1, width + 1)
    return mx.logical_and(steps >= lengths[:, 0:1], steps <= lengths[:, 1:])


def loss(model, batch, lengths):
    inputs, targets = batch[:, :-1], batch[:, 1:]
    logits = model(inputs)
    mask = completion_mask(lengths, targets.shape[1])
    ce = nn.losses.cross_entropy(logits, targets) * mask
    ntoks = mask.sum()
    return ce.astype(mx.float32).sum() / ntoks, ntoks


def install():
    """Make `mlx_lm.lora` train and evaluate with this loss."""
    from functools import partial

    from mlx_lm import lora
    from mlx_lm.tuner import trainer

    lora.train = partial(trainer.train, loss=loss)
    lora.evaluate = partial(trainer.evaluate, loss=loss)
