"""Qwen4-35B-A3B NVFP4 Abliterated (satellitedown) — FastQ-RHT16 for Infernix.

The checkpoint declares ``Qwen4MoeForConditionalGeneration``; the stock Qwen4 recipes
require ``Qwen4ExpForCausalLM`` (renaming the class changes neither the shape nor the
values of the tensors). From there the fork's native recipe takes over: bit-exact
NVFP4 experts, bit-exact vision, the Q8/Q4 MTP drafter and FastQ-RHT16 for the dense
part (HC mixers, QSA, output_head, gdn/shared) — the same build class as the
eugene-kamenev artifact, ablation included.
"""

from tools.convert.official_recipes import qwen4_35b_a3b_fastq_rht16


def configure(model, recipe, sources):
    model.config["architectures"] = ["Qwen4ExpForCausalLM"]
    qwen4_35b_a3b_fastq_rht16(model, recipe, sources)
