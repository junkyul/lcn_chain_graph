# benchmark_scaling_directions Shared Benchmark Export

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

- `benchmark_scaling_directions_n32_1.lcn`: source `alarm_cascade_sites8_seed0072` with 32 atoms and 63 sentences.
- `benchmark_scaling_directions_n24_2.lcn`: source `clinic_referral_chain_stages4_team4_seed0073` with 24 atoms and 39 sentences.

## Algorithm Guidance

- Recommended by manifest: `ariel`
- Explicit override-only algorithms: `ibp, ccte, ccte_e, approxlp`
- Manifest default: `ariel`, which is the most stable downstream option for these exported bundles in `codes/LCN`.
- Keep non-`ariel` algorithms as explicit overrides for targeted solver checks; heavier bundles can still fail or overflow on alternative approximate paths.
