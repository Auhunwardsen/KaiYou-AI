# Comparing implementations

Run checks from the source root. Keep personal data, native binaries and screenshots outside the repository.

| Question | How to check | What the result means |
| --- | --- | --- |
| Does a streamed table remain readable? | `python dev/evaluations/noca/fixture.py --check` | Checks four synthetic text layouts without Tk. See the [viewer guide](noca/README.md) for visual inspection. No NOCA session runs. |
| Does the scoring logic work? | `python -m pytest -q dev/test_answer_eval.py dev/evaluations/test_answer_eval.py` | Tests the legacy and current scorers without a model server. |
| Can a model use the supplied reference? | `python dev/evaluations/answer_eval.py` | Requires an existing local Ollama with `qwen3.5:4b` and `nomic-embed-text`. Runs a temporary profile and emits JSON records. |
| Does the Rust raster stage match NumPy? | [Build and run the Windows benchmark](raster/README.md) | Compares synthetic mesh results, median times and traced allocations. It excludes projection and shading. |
| Can the compute layer reuse or resume work? | `python dev/evaluations/measure_compute.py` | Reports JSON and **rewrites** [compute_quality.json](compute_quality.json). Review the diff before keeping it. |

## Read the answer evaluation

Compare the same six cases with and without the synthetic reference. They exercise factual recall, synthesis, an unknown answer, structured output, a longer sequence and refusal of a malformed tool request. Look at each case and the paired totals. Check that reference-dependent answers improve without causing unsupported answers elsewhere.

The current script fixes the model names. Running it does not evaluate another provider or prove NOCA readiness. For the [migration comparison](../../docs/AI.md), record candidate runtime, model, quantization, context size, hardware and whether the model was already loaded. Measure first-token delay, peak memory, cancellation and repeatability separately from answer correctness.
