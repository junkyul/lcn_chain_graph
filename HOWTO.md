# HOWTO

This guide is for users who want to inspect an `.lcn` file, understand a checked-in benchmark bundle, or run downstream solver experiments without tracing the full benchmark-generation pipeline.

## 1. Start With the Right Entry Point

Use this table first.

| If you want to... | Start here |
| --- | --- |
| inspect one `.lcn` file | `inspect-lcn`, `structural-report`, `verify-problem` |
| run a checked-in benchmark | `benchmarks/<tier>/<set>/run_benchmark.py` or the inner `benchmarks/<set>/` mirror |
| understand a benchmark bundle | `benchmark_manifest.json`, `metadata/`, `reports/`, `scenarios/` |
| compare previous solver runs | `benchmarks/evaluations/` |
| generate or export a new set | `generate-family`, `generate-suite`, `export-lcn-benchmark` |

For most users, the right starting point is a checked-in bundle under `benchmarks/`.

## 2. Where Things Live

| Path | Purpose |
| --- | --- |
| `benchmarks/` | Checked-in benchmark bundles |
| `benchmarks/main_release/` | Default paper-facing benchmark library |
| `benchmarks/supplemental_reference/` | Compact and reference-oriented bundles |
| `benchmarks/smoke_debug/` | Fast smoke tests and debugging bundles |
| `benchmarks/evaluations/` | Solver outputs regrouped by benchmark id |
| `artifacts/generated/` | Local generated outputs and validation reports |

Inside a checked-in benchmark bundle you will usually find:

- `benchmark_manifest.json`: top-level bundle manifest
- `run_benchmark.py`: portable runner for the bundle
- `README.md`: quick-start for using the bundle outside this repository
- `lcn/`: canonical exported `.lcn` files
- `benchmarks/<set-name>/`: experiment-ready mirror for `codes/LCN`
- `metadata/`: per-instance metadata
- `reports/`: structural reports
- `scenarios/`: human-readable scenario notes

Use the inner `benchmarks/<set-name>/` directory when calling downstream `codes/LCN` experiments directly.

## 3. Checked-In Benchmark Sets

| Set | Tier | Purpose |
| --- | --- | --- |
| `benchmark_scaling_directions` | main_release | Contrast bounded-width scaling with width-growing scaling |
| `paper_scaling_directions` | main_release | Paper-facing scaling comparison |
| `maintenance_scaling` | main_release | Increasing-stage maintenance instances |
| `supreme_court_judicial_power_source_variants` | main_release | Compare aligned single-source releases |
| `supreme_court_judicial_power_release_comparison` | main_release | Compare release policies |
| `supreme_court_judicial_power_credal_source_comparison` | main_release | Compare credal source releases |
| `supreme_court_judicial_power_dual_source_credal` | main_release | Exported dual-source credal release |
| `paper_ready_small` | supplemental_reference | Compact mixed suite |
| `supreme_court_judicial_power_variants` | supplemental_reference | Point and bootstrap Supreme Court variants |
| `supreme_court_judicial_power_smoke` | smoke_debug | Reduced three-justice smoke slice |
| `supreme_court_judicial_power_xmrf_smoke` | smoke_debug | XMRF-backed smoke slice |

Practical rule of thumb:

- start with `main_release` for paper-facing runs,
- use `supplemental_reference` for compact reruns and reference comparisons,
- use `smoke_debug` for fast parser and downstream smoke tests.

## 4. How to Read a Benchmark Bundle

### 4.1 If You Have the Whole Bundle

Read these files in this order:

1. `benchmark_manifest.json`
2. `metadata/<instance>.metadata.json`
3. `reports/<instance>.structural_report.json`
4. `scenarios/<instance>.scenario.md`

What they tell you:

- `benchmark_manifest.json`: bundle identity, represented families, canonical `.lcn` paths, experiment mirrors, instance parameters, and downstream algorithm guidance
- `metadata/*.metadata.json`: source family, instance name, parameters, query templates, and atom descriptions
- `reports/*.structural_report.json`: chain-graph status, component sizes, family scopes, width proxy, and parent-component structure
- `scenarios/*.scenario.md`: plain-language story, proposition meaning, and structural notes

### 4.2 If You Only Have the `.lcn` File

Many `.lcn` files carry header comments such as:

```text
# Title: ...
# Summary: ...
# Benchmark Family: ...
# AtomName: atom description
```

To recover structure from the file alone:

```bash
uv run lcn-chain-graph inspect-lcn path/to/model.lcn --output-json inspect.json
```

## 5. Core Inspection and Validation Commands

Use these commands depending on the question you are trying to answer.

### 5.1 Recover the Derived Structure

```bash
uv run lcn-chain-graph inspect-lcn path/to/model.lcn --output-json inspect.json
```

Use this when you want atoms, sentence counts, directed and undirected edges, chain components, and decomposition output when the model is already a chain graph.

### 5.2 Get a Compact Structural Summary

```bash
uv run lcn-chain-graph structural-report path/to/model.lcn --output-json structural_report.json
```

Important fields:

- `is_chain_graph`
- `num_components`
- `component_sizes`
- `family_scope_sizes`
- `max_family_scope_size`
- `width_proxy`
- `max_parent_component_size`
- `has_compound_parent_components`

### 5.3 Build the Decomposition Skeleton

```bash
uv run lcn-chain-graph build-skeleton path/to/model.lcn --output-json skeleton.json
```

Use this when you want the decomposition families, scope grouping, execution order, and message scaffold.

### 5.4 Verify One Problem End to End

```bash
uv run lcn-chain-graph verify-problem path/to/model.lcn --output-json verification.json
```

This checks:

- structure validity,
- decomposition planning,
- sentence-to-family assignment consistency,
- exact small-model truth-table comparisons when the model is small enough.

Key output fields:

- `structure_validation.is_chain_graph`
- `decomposition_plan.strategy`
- `assignment_verification.all_sentence_assignments_valid`
- `exact_validation.status`
- `exact_validation.all_sentence_fractions_match`

### 5.5 Validate an Exported Bundle

```bash
uv run lcn-chain-graph validate-benchmark-export benchmarks/main_release/benchmark_scaling_directions --output-json validate_export.json
```

This checks manifest structure, mirrored files, stored reports against recomputed reports, metadata consistency, and benchmark-level downstream guidance.

### 5.6 Compare Against `codes/LCN`

```bash
uv run lcn-chain-graph check-lcn-compatibility benchmarks/main_release/benchmark_scaling_directions --lcn-source-root ../codes/LCN --output-json compatibility.json
```

Use this when you want parser and format compatibility against the sibling downstream codebase.

## 6. Running Downstream Solvers

### 6.1 Run a Checked-In Benchmark Set

```bash
bash scripts/run_lcn_experiment.sh benchmarks/main_release/benchmark_scaling_directions/benchmarks/benchmark_scaling_directions --benchmark benchmark_scaling_directions_repo
```

What the wrapper does:

- points to the sibling `../codes/LCN` checkout by default,
- supplies required Python dependencies through `uv`,
- reads `benchmark_manifest.json` when available,
- uses manifest-recommended algorithms if `--algorithms` is omitted,
- refuses to reuse non-empty result files unless `--allow-resume` is passed.

### 6.2 Run an Exported Ad Hoc Benchmark Set

```bash
bash scripts/run_lcn_experiment.sh artifacts/generated/example_export/benchmark_scaling_directions/benchmarks/benchmark_scaling_directions --benchmark benchmark_scaling_directions_export
```

### 6.3 Run a Directory of Your Own `.lcn` Files

```bash
mkdir -p /tmp/my_lcn_run
cp path/to/model.lcn /tmp/my_lcn_run/
bash scripts/run_lcn_experiment.sh /tmp/my_lcn_run --benchmark my_lcn_run --algorithms ariel
```

Pass `--algorithms` explicitly here because a plain directory of `.lcn` files has no manifest-driven recommendation.

### 6.4 Run a Whole Export Root as One Campaign

```bash
uv run python scripts/run_benchmark_campaign.py artifacts/generated/my_export_root --lcn-source-root ../codes/LCN --time-limit 180
```

The campaign output contains:

- `summary.json`
- `summary.md`
- `validation/`
- `logs/<benchmark>/`
- `results/`

Current downstream guidance:

- checked-in bundles default to `ariel`,
- non-`ariel` solvers should be treated as explicit override paths,
- local export validation is the primary structural check.

Prerequisites:

- `ipopt` on `PATH`
- a sibling `codes/LCN` checkout, or an explicit `--lcn-source-root`

## 7. Available Benchmark Families

| Family ID | Domain | Main Idea | Scale Controls |
| --- | --- | --- | --- |
| `alarm_response` | alarm response | small alarm-driven local response component | none |
| `clinic_triage` | clinic workflow | forward workflow with local callback coupling | none |
| `maintenance_escalation` | maintenance operations | repeated review-repair stages | `num_stages` |
| `alarm_cascade` | cascading alarms | fixed local site component repeated along a chain | `num_sites` |
| `clinic_referral_chain` | clinic referrals | review team at each stage | `num_stages`, `team_size` |
| `wildfire_evacuation_chain` | wildfire response | fixed local zone component with forward propagation | `num_zones` |
| `specialist_board_chain` | specialist board review | wide board component before stage decision | `num_stages`, `board_size` |
| `supreme_court_judicial_power` | full Supreme Court family | issue atom plus learned justice component | `variant`, `parameter_source` |
| `supreme_court_judicial_power_smoke` | reduced Supreme Court slice | small induced justice subgraph | `variant`, `parameter_source` |
| `supreme_court_judicial_power_dual_source_credal` | dual-source Supreme Court release | union graph with pooled intervals | fixed policy |

Supreme Court comparison suites are also exposed directly:

- `supreme_court_judicial_power_source_variants`
- `supreme_court_judicial_power_release_comparison`
- `supreme_court_judicial_power_credal_source_comparison`

## 8. Logical Form and Parameter Choices

The parser expects sentences of the form:

```text
label: lower <= P(phi | psi) <= upper
```

or, without conditioning:

```text
label: lower <= P(phi) <= upper
```

The formula language uses Boolean expressions over proposition atoms, including `and`, `or`, and `not`.

Repository conventions:

- multi-atom `phi` formulas create undirected structure among the atoms in `phi`,
- atoms in `given` create directed edges into the atoms in `phi`,
- if both directions are implied, the relation collapses to undirected structure.

Examples:

```text
component_1: 0.18 <= P(Call and Concern) <= 0.38
link_2: 0.55 <= P(Call and Concern | Alarm) <= 0.82
```

For synthetic and template-driven families:

- atom priors sample centers from `0.08` to `0.35` and widths from `0.03` to `0.12`,
- component relations sample centers from `0.18` to `0.60` and widths from `0.04` to `0.16`,
- conditional links sample centers from `0.20` to `0.78` and widths from `0.04` to `0.18`,
- wider formulas shrink effective interval width,
- multi-atom component priors are clamped against singleton priors.

For Supreme Court families:

- the issue prior is fixed to `133 / 893`,
- `point` uses fitted single-value conditionals,
- `bootstrap` uses one source track and bootstrap-derived intervals,
- `credal` uses interval-valued releases centered on fitted conditionals,
- the dual-source credal release pools bootstrap evaluations across HITON and XMRF.

The current XMRF path uses issue-9 nodewise logistic neighborhood selection with EBIC scoring, followed by fixed-graph bootstrap refits.

## 9. How to Control Problem Size

Use family-specific parameters when generating scalable families.

Examples:

```bash
uv run lcn-chain-graph generate-family maintenance_escalation --output-dir artifacts/generated/example_demo --instance-parameter num_stages=5
uv run lcn-chain-graph generate-family alarm_cascade --output-dir artifacts/generated/example_demo --instance-parameter num_sites=12
uv run lcn-chain-graph generate-family clinic_referral_chain --output-dir artifacts/generated/example_demo --instance-parameter num_stages=4 --instance-parameter team_size=5
uv run lcn-chain-graph generate-family wildfire_evacuation_chain --output-dir artifacts/generated/example_demo --instance-parameter num_zones=10
uv run lcn-chain-graph generate-family specialist_board_chain --output-dir artifacts/generated/example_demo --instance-parameter num_stages=5 --instance-parameter board_size=6
```

Interpretation:

- `num_stages`: add repeated stages
- `num_sites`: add local sites with fixed local width
- `team_size`: widen the local review component
- `num_zones`: add local zones with fixed local width
- `board_size`: widen the specialist-board component

For Supreme Court families:

- `variant=point` gives point-valued locals,
- `variant=bootstrap` gives single-source bootstrap intervals,
- `parameter_source=hiton` uses executed HITON artifacts,
- `parameter_source=xmrf` uses the paper-aligned XMRF path.

The dual-source credal family is fixed and does not take scale overrides.

## 10. Minimal Workflows

### Understand a Single `.lcn`

```bash
uv run lcn-chain-graph inspect-lcn path/to/model.lcn --output-json inspect.json
uv run lcn-chain-graph structural-report path/to/model.lcn --output-json structural_report.json
uv run lcn-chain-graph verify-problem path/to/model.lcn --output-json verification.json
```

### Understand a Checked-In Benchmark Instance

1. Open `benchmark_manifest.json`.
2. Find the matching instance under `instances`.
3. Read the matching metadata, report, and scenario files.
4. Re-run `inspect-lcn` or `verify-problem` on the canonical `.lcn` file in `lcn/` if needed.

### Run a Curated Repo Benchmark Through Downstream Solvers

```bash
bash scripts/run_lcn_experiment.sh benchmarks/smoke_debug/supreme_court_judicial_power_smoke/benchmarks/supreme_court_judicial_power_smoke --benchmark supreme_court_judicial_power_smoke_run
```

## 11. Generating or Exporting New Sets

Create new benchmark instances:

```bash
uv run lcn-chain-graph generate-family clinic_referral_chain --output-dir artifacts/generated/example_family --instance-parameter num_stages=4 --instance-parameter team_size=4
uv run lcn-chain-graph generate-suite paper_scaling_directions --output-dir artifacts/generated/example_suite
uv run lcn-chain-graph export-lcn-benchmark --suite-id paper_scaling_directions --output-dir artifacts/generated/example_export
```

Refresh the checked-in benchmark library:

```bash
bash scripts/export_repo_benchmarks.sh
```

Refresh the evaluation catalog grouped by benchmark id:

```bash
bash scripts/refresh_repo_evaluations.sh
```

If you only want to run experiments, you usually do not need to regenerate anything. Work directly from the checked-in bundles under `benchmarks/`.
