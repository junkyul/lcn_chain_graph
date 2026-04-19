# Repo Benchmark Sets

This folder stores curated experiment-ready benchmark exports owned by the repository.

Each leaf benchmark bundle now lives under one of three tier subdirectories:

- `main_release/`
- `supplemental_reference/`
- `smoke_debug/`
- `evaluations/`: tracked algorithm execution results grouped by benchmark id.

## Release Tiers

Treat the checked-in sets in this folder as one benchmark library with three release tiers.

### Main Release Sets

These are the default paper-facing and public-facing benchmark sets.

- `main_release/benchmark_scaling_directions/`: bounded-width versus width-growing benchmark comparison.
- `main_release/paper_scaling_directions/`: paper-oriented bounded-width versus width-growing comparison.
- `main_release/maintenance_scaling/`: repeated-family scaling suite for maintenance escalation stages.
- `main_release/supreme_court_judicial_power_source_variants/`: source-comparison suite over aligned HITON and XMRF single-source credal releases.
- `main_release/supreme_court_judicial_power_release_comparison/`: release-comparison suite over single-source credal, bootstrap, and pooled dual-source credal releases.
- `main_release/supreme_court_judicial_power_credal_source_comparison/`: credal-source-comparison suite over HITON bootstrap, XMRF bootstrap, and pooled dual-source credal releases.
- `main_release/supreme_court_judicial_power_dual_source_credal/`: union-graph, pooled-bootstrap credal release over the HITON and XMRF source tracks.

### Supplemental Or Reference Sets

These are curated and checked in, but they are better treated as compact reference bundles, quick-start bundles, or source-policy reference bundles rather than the default public comparison track.

- `supplemental_reference/paper_ready_small/`: compact mixed suite for quick-start demos, regression checks, and small-scale paper examples.
- `supplemental_reference/supreme_court_judicial_power_variants/`: data-backed full Supreme Court bundle that keeps the dedicated point and bootstrap releases available for reference and targeted reruns.

### Smoke And Debug Sets

These sets are intentionally small or specialized and should be treated as downstream smoke/debugging artifacts rather than the primary release benchmark sets.

- `smoke_debug/supreme_court_judicial_power_smoke/`: reduced Rehnquist-Kennedy-Thomas sanity-check slice used for fast downstream smoke tests.
- `smoke_debug/supreme_court_judicial_power_xmrf_smoke/`: reduced smoke slice that keeps the same three-justice sanity check but swaps to the XMRF re-estimation path.

When in doubt:

- cite or compare against the main release sets,
- use the supplemental/reference sets for compact examples or policy-specific reruns,
- use the smoke/debug sets only for fast validation, parser checks, or solver triage.

The tier folders are catalog structure only. The shareable unit is still the leaf benchmark bundle directory itself.

The Supreme Court comparison track now exposes three explicit problem categories:

- `source_comparison`: `supreme_court_judicial_power_source_variants/`
- `release_comparison`: `supreme_court_judicial_power_release_comparison/`
- `credal_source_comparison`: `supreme_court_judicial_power_credal_source_comparison/`

Those three suites carry a suite-level `problem_category` block in their manifests so users and downstream tooling can distinguish the category without reverse-engineering file names. Public single-source comparison releases are now interval-valued throughout the comparison track; the old point release remains only in the dedicated variants and smoke/debugging sets. The two categories that include the pooled dual-source credal instance are ready for export validation and structural solver handoff, but that pooled instance remains the current heavy Ariel runtime boundary.

Each benchmark set contains:

- `benchmark_manifest.json`: export manifest, structural metadata, and downstream algorithm guidance.
- `run_benchmark.py`: self-contained portable runner copied into the bundle.
- `README.md`: quick-start instructions for using the shared folder outside this repository.
- `lcn/`: canonical exported `.lcn` files.
- `benchmarks/<set-name>/`: experiment-ready mirror for `codes/LCN/experiments/run_experiment.py`.
- `metadata/`, `reports/`, and `scenarios/`: repo-local inspection artifacts.

The intent is that a single benchmark-set folder can now be shared directly. A recipient only needs that folder, a `codes/LCN` checkout, and an environment with `ipopt` available.

The `evaluations/` catalog is separate from those shareable bundles. It reorganizes the tracked contents of `results/` by benchmark id so it is easier to see which runs and algorithms have already been executed for a given benchmark.

Run a downstream experiment against one checked-in main-release set with:

```bash
bash scripts/run_lcn_experiment.sh benchmarks/main_release/benchmark_scaling_directions/benchmarks/benchmark_scaling_directions --benchmark benchmark_scaling_directions_repo
```

Run the same checked-in set through its own portable shared-bundle entry point with:

```bash
python benchmarks/main_release/benchmark_scaling_directions/run_benchmark.py --lcn-source-root /path/to/LCN
```

The manifests currently recommend `ariel` by default for downstream runs. Use `validate-benchmark-export` first if you need a local structural check without relying on downstream solver behavior.
