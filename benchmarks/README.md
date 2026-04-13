# Repo Benchmark Sets

This folder stores curated experiment-ready benchmark exports owned by the repository.

Available benchmark sets:

- `paper_ready_small/`: compact smoke-test suite mixing realistic and scalable families.
- `maintenance_scaling/`: repeated-family scaling suite for maintenance escalation stages.
- `benchmark_scaling_directions/`: bounded-width versus width-growing benchmark comparison.
- `paper_scaling_directions/`: paper-oriented bounded-width versus width-growing comparison.
- `supreme_court_judicial_power_variants/`: data-backed Supreme Court judicial-power benchmark with point and bootstrap interval variants.
- `supreme_court_judicial_power_dual_source_credal/`: union-graph, pooled-bootstrap credal release over the HITON and XMRF source tracks.
- `supreme_court_judicial_power_smoke/`: reduced Rehnquist-Kennedy-Thomas sanity-check slice used for fast downstream smoke tests.
- `supreme_court_judicial_power_xmrf_smoke/`: reduced smoke slice that keeps the same three-justice sanity check but swaps to the XMRF re-estimation path.

Each benchmark set contains:

- `benchmark_manifest.json`: export manifest, structural metadata, and downstream algorithm guidance.
- `lcn/`: canonical exported `.lcn` files.
- `benchmarks/<set-name>/`: experiment-ready mirror for `codes/LCN/experiments/run_experiment.py`.
- `metadata/`, `reports/`, and `scenarios/`: repo-local inspection artifacts.

Refresh or rebuild the checked-in sets with:

```bash
bash scripts/export_repo_benchmarks.sh
```

Run a downstream experiment against one set with:

```bash
bash scripts/run_lcn_experiment.sh benchmarks/benchmark_scaling_directions/benchmarks/benchmark_scaling_directions --benchmark benchmark_scaling_directions_repo
```

The manifests currently recommend `ariel` by default for downstream runs. Use `validate-benchmark-export` first if you need a local structural check without relying on downstream solver behavior.
