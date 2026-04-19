# supreme_court_judicial_power_credal_source_comparison Shared Benchmark Export

This folder is a shareable solver-facing benchmark bundle. It is self-describing and does not require the `lcn_chain_graph` codebase to run.

## Requirements

- a `codes/LCN` checkout on the receiving machine
- a Python environment that can run `codes/LCN/experiments/run_experiment.py`
- `ipopt` available on `PATH`

## Run The Bundle

Use the included portable runner from this directory:

```bash
python run_benchmark.py --lcn-source-root /path/to/LCN
```

Choose algorithms explicitly when needed:

```bash
python run_benchmark.py --lcn-source-root /path/to/LCN --algorithms ariel
python run_benchmark.py --lcn-source-root /path/to/LCN --algorithms ibp ccte
```

Any additional `codes/LCN/experiments/run_experiment.py` options can be passed through directly, for example:

```bash
python run_benchmark.py --lcn-source-root /path/to/LCN --time-limit 180 --verbosity 1
```

The runner reads `benchmark_manifest.json`, resolves the experiment input mirror automatically, defaults to manifest-recommended algorithms when `--algorithms` is omitted, and refuses to reuse non-empty result files unless `--allow-resume` is passed.

## Bundle Layout

- `benchmark_manifest.json`: portable bundle manifest and runner metadata
- `run_benchmark.py`: standalone runner copied from this repository
- `lcn/`: canonical exported `.lcn` files
- `benchmarks/`: `codes/LCN` experiment-ready input mirror
- `metadata/`, `reports/`, `scenarios/`: inspection artifacts

## Instances

- `supreme_court_judicial_power_credal_source_comparison_n10_1.lcn`: source `supreme_court_judicial_power_bootstrap_seed0000` with 10 atoms and 369 sentences.
- `supreme_court_judicial_power_credal_source_comparison_n10_2.lcn`: source `supreme_court_judicial_power_xmrf_bootstrap_seed0000` with 10 atoms and 345 sentences.
- `supreme_court_judicial_power_credal_source_comparison_n10_3.lcn`: source `supreme_court_judicial_power_dual_source_credal_pooled_seed0000` with 10 atoms and 1009 sentences.

## Algorithm Guidance

- Recommended by manifest: `ariel`
- Explicit override-only algorithms: `ibp, ccte, ccte_e, approxlp`
- Manifest default: `ariel`, which is the most stable downstream option for these exported bundles in `codes/LCN`.
- Keep non-`ariel` algorithms as explicit overrides for targeted solver checks when you need broader solver coverage.
