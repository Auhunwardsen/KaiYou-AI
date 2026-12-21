# Development evaluations

Use isolated inputs to compare implementation changes before enabling them in KaiYou.
Run the [transcript fixture](noca/README.md) to check four synthetic streaming layouts.
Build the [raster benchmark](raster/README.md) to compare the NumPy and Rust pixel results.
Both report findings to the terminal. Neither starts a background service.
From the repository root, run `python dev/evaluations/answer_eval.py` against an existing local Ollama with the models named in the script.
Run `python dev/evaluations/measure_compute.py` to check memoization, derivation, peak load, and resume. It reports JSON and updates [the checked-in measurement](compute_quality.json).
Run `python -m pytest -q dev/evaluations/test_answer_eval.py` to verify scoring without a model server.
Keep native binaries and generated screenshots outside the repository.
