# HOWTO

This document is for users who want to take an existing `.lcn` file or a checked-in benchmark export and run analysis or experiments without understanding how the benchmark was generated.

It focuses on:

- what benchmark domains are available,
- where the checked-in benchmark sets live,
- how to read the metadata around a benchmark,
- how to recover graph structure and decomposition from an `.lcn`,
- how to check that an artifact is structurally valid,
- how to run downstream solvers.

## 1. Where Benchmark Sets Live

There are two common places to look:

- `benchmarks/`: curated, checked-in, experiment-ready benchmark exports owned by the repository.
- `artifacts/generated/`: ad hoc outputs from local generation, export, validation, or revalidation runs.

For most users, `benchmarks/` is the right starting point.

Each checked-in benchmark set under `benchmarks/` contains:

- `benchmark_manifest.json`: top-level manifest for the set.
- `lcn/`: canonical exported `.lcn` files.
- `benchmarks/<set-name>/`: experiment-ready mirror for downstream `codes/LCN` runs.
- `metadata/`: per-instance metadata JSON files.
- `reports/`: per-instance structural report JSON files.
- `scenarios/`: human-readable scenario notes.

The experiment-ready mirror under `benchmarks/<set-name>/benchmarks/<set-name>/` is the directory you pass to downstream `codes/LCN` experiments.

## 2. Checked-In Benchmark Sets

The curated benchmark sets currently checked into this repository are:

| Set | Location | What It Contains |
| --- | --- | --- |
| `paper_ready_small` | `benchmarks/paper_ready_small/` | A compact mixed suite with fixed-size realistic families plus one scalable family instance. |
| `maintenance_scaling` | `benchmarks/maintenance_scaling/` | Repeated maintenance-escalation instances with increasing numbers of stages. |
| `benchmark_scaling_directions` | `benchmarks/benchmark_scaling_directions/` | A contrast between bounded-width scaling and width-growing scaling. |
| `paper_scaling_directions` | `benchmarks/paper_scaling_directions/` | A paper-oriented contrast between bounded-width and width-growing scaling. |
| `supreme_court_judicial_power_variants` | `benchmarks/supreme_court_judicial_power_variants/` | The Supreme Court judicial-power benchmark in point and bootstrap variants. |
| `supreme_court_judicial_power_dual_source_credal` | `benchmarks/supreme_court_judicial_power_dual_source_credal/` | The first exported dual-source credal Supreme Court release. |
| `supreme_court_judicial_power_smoke` | `benchmarks/supreme_court_judicial_power_smoke/` | A reduced three-justice Supreme Court smoke-test slice. |
| `supreme_court_judicial_power_xmrf_smoke` | `benchmarks/supreme_court_judicial_power_xmrf_smoke/` | The same reduced smoke slice, but using the XMRF parameter source. |

To see the checked-in benchmark export layout, start with `benchmarks/README.md`.

## 3. Available Benchmark Domains

The benchmark-family registry is broader than the checked-in sets. The currently available domains are:

| Family ID | Domain | Main Structural Idea | Scale Controls |
| --- | --- | --- | --- |
| `alarm_response` | Alarm / resident response | Directed causes into alarm, undirected `Call`-`Concern` child component | none |
| `clinic_triage` | Clinic workflow | Directed triage/testing flow with undirected callback/follow-up coordination | none |
| `maintenance_escalation` | Maintenance operations | Repeated review-repair stage, repair feeds next stage | `num_stages` |
| `alarm_cascade` | Cascading local alarms | Fixed local response component at each site, single alarm signal propagates forward | `num_sites` |
| `clinic_referral_chain` | Multi-stage clinic referrals | Review team at each stage, team size widens the local component | `num_stages`, `team_size` |
| `wildfire_evacuation_chain` | Wildfire response | Fixed local shelter/patrol component per zone, single evacuation signal propagates | `num_zones` |
| `specialist_board_chain` | Specialist review board | Board members form a wide local component before stage decision | `num_stages`, `board_size` |
| `supreme_court_judicial_power` | Data-backed Supreme Court judicial-power cases | One issue atom feeding a learned nine-justice undirected component | `variant`, `parameter_source` |
| `supreme_court_judicial_power_smoke` | Reduced Supreme Court smoke slice | One issue atom plus the induced Rehnquist-Kennedy-Thomas component | `variant`, `parameter_source` |
| `supreme_court_judicial_power_dual_source_credal` | Dual-source Supreme Court credal release | Union graph over HITON and XMRF with pooled local intervals | fixed policy |

To list the registered families directly from the CLI:

```bash
uv run lcn-chain-graph list-families
```

## 4. Domain Descriptions

### 4.1 Fixed-Size Realistic Domains

`alarm_response`

- Story: burglary and earthquake drive an alarm; alarm drives a coupled call-and-concern response.
- Typical logical pattern: singleton priors plus a multi-atom child formula such as `Call and Concern`.
- Best use: a small sanity-check benchmark for structure derivation and decomposition.

`clinic_triage`

- Story: symptoms drive triage, triage drives testing, and callback/follow-up stay coupled.
- Typical logical pattern: a forward directed workflow with one local undirected coordination component.
- Best use: a realistic small benchmark with both directed and undirected structure.

### 4.2 Parametric and Scaling Domains

`maintenance_escalation`

- Story: issue signals pass through repeated review and repair stages.
- Scale control: `num_stages`.
- Structural effect: more stages increase total problem size while keeping the local stage pattern fixed.

`alarm_cascade`

- Story: each site has a local alarm-response module and can trigger the next site downstream.
- Scale control: `num_sites`.
- Structural effect: problem size grows, but local width stays bounded because each site keeps a fixed `Call_i` / `Concern_i` component.

`clinic_referral_chain`

- Story: each stage has a review team whose decision feeds the next referral stage.
- Scale controls: `num_stages`, `team_size`.
- Structural effect: larger `team_size` widens the local component and makes decomposition families larger.

`wildfire_evacuation_chain`

- Story: smoke in one zone drives an evacuation decision and a coupled shelter/patrol response, then the signal moves to the next zone.
- Scale control: `num_zones`.
- Structural effect: bounded-width scaling with increasing overall size.

`specialist_board_chain`

- Story: a case is reviewed by a board of specialists, then passed to the next stage.
- Scale controls: `num_stages`, `board_size`.
- Structural effect: larger `board_size` widens the local component.

### 4.3 Supreme Court Domains

`supreme_court_judicial_power`

- Story: one issue atom, `issue_judicial_power`, feeds justice-vote atoms for the Rehnquist Court.
- Structure: the issue atom is a directed parent of every justice vote; the justice votes form one learned undirected component.
- Variants: `point` and `bootstrap`.
- Parameter sources: `hiton` and `xmrf`.

`supreme_court_judicial_power_smoke`

- Story: same logical setting, but restricted to the induced Rehnquist-Kennedy-Thomas subgraph.
- Best use: fast parser and downstream smoke tests.

`supreme_court_judicial_power_dual_source_credal`

- Story: the same logical benchmark, but with a fixed credal release built from two source tracks.
- Structure: union of the HITON and XMRF justice interaction graphs.
- Intervals: pooled empirical 2.5% to 97.5% quantiles over both bootstrap sources.

## 5. Logical Form Used in the Domains

The parser expects each sentence to have the form:

```text
label: lower <= P(phi | psi) <= upper
```

or, for an unconditional sentence:

```text
label: lower <= P(phi) <= upper
```

The formula language supports Boolean expressions over proposition atoms, including `and`, `or`, and `not`.

Important conventions in this repository:

- Multi-atom `phi` formulas create undirected structure among the atoms appearing in `phi`.
- Atoms appearing in `given` create directed edges into the atoms appearing in `phi`.
- If both directions of a directed relation are implied by sentences, the derived structure collapses that pair into an undirected relation.

Examples:

```text
component_1: 0.18 <= P(Call and Concern) <= 0.38
link_2: 0.55 <= P(Call and Concern | Alarm) <= 0.82
```

For the Supreme Court benchmarks, the query layer also uses larger Boolean formulas such as:

- unanimity formulas over all justice vote atoms,
- exact-`k` liberal-majority formulas,
- the same formulas restricted to the reduced smoke-test slice.

The repository prefers long-form operators such as `and`, `or`, and `not`.

## 6. How to Understand the Metadata Around a Given `.lcn`

There are two cases.

### 6.1 You Have an Exported Benchmark Directory

Suppose you have a directory like `benchmarks/paper_scaling_directions/`.

Read these files first:

- `benchmark_manifest.json`
- `metadata/<instance>.metadata.json`
- `reports/<instance>.structural_report.json`
- `scenarios/<instance>.scenario.md`

What each file tells you:

`benchmark_manifest.json`

- identifies the benchmark set,
- lists the family IDs represented in the set,
- points to the canonical `.lcn` file and experiment mirror for each instance,
- records `instance_parameters`,
- records downstream algorithm guidance in `recommended_run_experiment` and `downstream_algorithm_guidance`.

`metadata/*.metadata.json`

- identifies the source family,
- records the instance name and instance parameters,
- lists the query templates associated with that instance,
- records atom descriptions.

`reports/*.structural_report.json`

- reports whether the derived structure is a chain graph,
- reports component sizes,
- reports family scope sizes and a width proxy,
- reports whether compound parent components are present.

`scenarios/*.scenario.md`

- explains the benchmark story in plain language,
- records structural-property notes,
- records the propositions and query meanings.

### 6.2 You Only Have the `.lcn` File

Even without companion JSON files, the `.lcn` usually contains header comments such as:

```text
# Title: ...
# Summary: ...
# Benchmark Family: ...
# AtomName: atom description
```

Those comments are parsed directly by `LCNModel.from_text(...)` and preserved as narrative metadata.

To inspect the structure from the file alone:

```bash
uv run lcn-chain-graph inspect-lcn path/to/model.lcn --output-json inspect.json
```

That gives you:

- the parsed title and benchmark-family tag when present,
- the derived mixed graph,
- the number of atoms and sentences,
- the decomposition if the derived structure is a chain graph.

## 7. How to Control Problem Size

For generated families, problem size is controlled through family-specific instance parameters.

Examples:

```bash
uv run lcn-chain-graph generate-family maintenance_escalation --output-dir artifacts/generated/manual_demo --instance-parameter num_stages=5

uv run lcn-chain-graph generate-family alarm_cascade --output-dir artifacts/generated/manual_demo --instance-parameter num_sites=12

uv run lcn-chain-graph generate-family clinic_referral_chain --output-dir artifacts/generated/manual_demo --instance-parameter num_stages=4 --instance-parameter team_size=5

uv run lcn-chain-graph generate-family wildfire_evacuation_chain --output-dir artifacts/generated/manual_demo --instance-parameter num_zones=10

uv run lcn-chain-graph generate-family specialist_board_chain --output-dir artifacts/generated/manual_demo --instance-parameter num_stages=5 --instance-parameter board_size=6
```

Interpretation of the scale controls:

- `num_stages`: adds more repeated stages to a chain.
- `num_sites`: adds more local sites while keeping each site template fixed.
- `team_size`: increases the width of the local review-team component.
- `num_zones`: adds more zones while keeping each zone template fixed.
- `board_size`: increases the width of the specialist-board component.

Supreme Court controls are different:

- `variant=point`: each local conditional is point-valued.
- `variant=bootstrap`: each local conditional is an interval induced from one source's bootstrap track.
- `parameter_source=hiton`: use the executed HITON source artifacts.
- `parameter_source=xmrf`: use the paper-aligned XMRF re-estimation path.

The dual-source credal family is fixed and does not accept scale overrides.

## 8. How Parameters or Credal Sets Were Chosen

### 8.1 Synthetic and Template-Driven Domains

The synthetic and hand-templated non-Supreme-Court families use the repository's interval parameterizer.

The current role-specific ranges are:

- atom priors: center sampled from `0.08` to `0.35`, width sampled from `0.03` to `0.12`
- component relations: center sampled from `0.18` to `0.60`, width sampled from `0.04` to `0.16`
- conditional links: center sampled from `0.20` to `0.78`, width sampled from `0.04` to `0.18`

The effective width shrinks as the formula scope grows.

Additionally:

- multi-atom component priors are clamped so they do not exceed the participating singleton priors,
- the goal is internal structural coherence rather than fitting an external dataset.

### 8.2 Supreme Court Domains

The Supreme Court families are data-backed and do not use the generic interval parameterizer.

Key choices:

- the issue prior is fixed to `133 / 893`, the empirical fraction of judicial-power cases,
- the full benchmark uses one issue atom plus nine justice-vote atoms,
- the smoke slice uses the induced three-justice subgraph over Rehnquist, Kennedy, and Thomas.

Point variant:

- each sentence uses the fitted conditional probability for one justice under one issue state and one neighbor-vote assignment,
- the lower and upper bounds are equal.

Bootstrap variant:

- the graph is fixed to one source track,
- each local interval is the empirical 2.5% to 97.5% quantile of the bootstrap-evaluated conditional probability.

Dual-source credal variant:

- the justice interaction graph is the union of the HITON and XMRF graphs,
- each local interval is built from pooled bootstrap evaluations across both source tracks,
- the released interval is again the empirical 2.5% to 97.5% quantile envelope.

XMRF-specific note:

- XMRF artifacts are cached under `artifacts/generated/supreme_court_sources/xmrf/`,
- the current XMRF path uses issue-9 nodewise logistic neighborhood selection with EBIC scoring, then fixed-graph bootstrap refits.

## 9. How to Recover Graph, Structure, Chain Graph, and Decomposition

### 9.1 Parse and Derive Structure

```bash
uv run lcn-chain-graph inspect-lcn path/to/model.lcn --output-json inspect.json
```

Use this when you want to recover:

- the parsed atoms and sentence count,
- the derived directed and undirected edges,
- the chain components,
- the decomposition if the structure is already a valid chain graph.

### 9.2 Get a Compact Structural Summary

```bash
uv run lcn-chain-graph structural-report path/to/model.lcn --output-json structural_report.json
```

Use this when you want the high-level shape of the problem:

- `is_chain_graph`
- `num_components`
- `component_sizes`
- `family_scope_sizes`
- `max_family_scope_size`
- `width_proxy`
- `max_parent_component_size`
- `has_compound_parent_components`

### 9.3 Build the Decomposition and Inference Skeleton

```bash
uv run lcn-chain-graph build-skeleton path/to/model.lcn --output-json skeleton.json
```

Use this when you want:

- the decomposition families,
- each local family scope,
- the sentence-to-scope grouping,
- the execution order,
- the subproblem and message-edge scaffold.

## 10. How to Verify That the Problem Was Generated Correctly

The main local verification command is:

```bash
uv run lcn-chain-graph verify-problem path/to/model.lcn --output-json verification.json
```

This does four things:

- derives the structure and checks whether it is a chain graph,
- builds either the exact decomposition or a fallback heuristic component order,
- checks sentence-to-family assignments,
- runs an exact small-model truth-table comparison when the atom count is small enough.

What to inspect in the output:

- `structure_validation.is_chain_graph`
- `decomposition_plan.strategy`
- `assignment_verification.all_sentence_assignments_valid`
- `exact_validation.status`
- `exact_validation.all_sentence_fractions_match`

Important limitation:

- the exact validation here is a structural truth-table check over local sentence satisfaction fractions,
- it is not full credal inference.

For exported benchmark directories, use the export validator as well:

```bash
uv run lcn-chain-graph validate-benchmark-export benchmarks/benchmark_scaling_directions --output-json validate_export.json
```

That checks:

- the manifest structure,
- the presence of mirrored files,
- stored structural reports against recomputed reports,
- metadata consistency,
- benchmark-level downstream algorithm guidance.

If you want to compare the local parser against `codes/LCN`, use:

```bash
uv run lcn-chain-graph check-lcn-compatibility benchmarks/benchmark_scaling_directions --lcn-source-root ../codes/LCN --output-json compatibility.json
```

## 11. How to Apply Solvers

### 11.1 Easiest Path: Run a Checked-In Benchmark Set

Use the experiment mirror under the set's `benchmarks/<set-name>/` directory.

Example:

```bash
bash scripts/run_lcn_experiment.sh benchmarks/benchmark_scaling_directions/benchmarks/benchmark_scaling_directions --benchmark benchmark_scaling_directions_repo
```

What the wrapper does:

- points downstream execution at the sibling `../codes/LCN` checkout by default,
- adds the required Python dependencies through `uv`,
- reads the benchmark manifest when available,
- automatically uses the manifest-recommended algorithms if you did not pass `--algorithms`,
- refuses to reuse non-empty result files unless you pass `--allow-resume`.

Current downstream guidance:

- the repository standardizes on `ariel` by default,
- non-`ariel` algorithms are currently treated as explicit override paths rather than the default.

Prerequisites:

- `ipopt` must be available on `PATH`,
- the sibling `codes/LCN` checkout must exist, or you must pass `--lcn-source-root`.

### 11.2 Run an Exported Ad Hoc Benchmark Set

If you generated a new export under `artifacts/generated/...`, use the same inner mirror layout.

Example:

```bash
bash scripts/run_lcn_experiment.sh artifacts/generated/manual_compat/benchmark_scaling_directions/benchmarks/benchmark_scaling_directions --benchmark benchmark_scaling_directions_manual
```

### 11.3 Run a Directory of Your Own `.lcn` Files

If you only have one `.lcn` file, create a directory for it and run downstream on that directory.

Example:

```bash
mkdir -p /tmp/my_lcn_run
cp path/to/model.lcn /tmp/my_lcn_run/
bash scripts/run_lcn_experiment.sh /tmp/my_lcn_run --benchmark my_lcn_run --algorithms ariel
```

Why pass `--algorithms` here:

- a plain directory of `.lcn` files has no `benchmark_manifest.json`,
- without a manifest, the wrapper has no benchmark-specific algorithm recommendation to infer.

If you prefer the explicit downstream command instead of the wrapper, the wrapper is just a convenience layer over `codes/LCN/experiments/run_experiment.py`.

## 12. Minimal Workflows

### Understand a Single `.lcn`

```bash
uv run lcn-chain-graph inspect-lcn path/to/model.lcn --output-json inspect.json
uv run lcn-chain-graph structural-report path/to/model.lcn --output-json structural_report.json
uv run lcn-chain-graph verify-problem path/to/model.lcn --output-json verification.json
```

### Understand a Checked-In Benchmark Instance

1. Open `benchmark_manifest.json` in the benchmark-set directory.
2. Find the matching instance under `instances`.
3. Read the corresponding `metadata`, `report`, and `scenario` files.
4. If needed, re-run `inspect-lcn` or `verify-problem` on the canonical `.lcn` file in `lcn/`.

### Run a Curated Repo Benchmark Through Downstream Solvers

```bash
bash scripts/run_lcn_experiment.sh benchmarks/supreme_court_judicial_power_smoke/benchmarks/supreme_court_judicial_power_smoke --benchmark supreme_court_judicial_power_smoke_run
```

## 13. Regenerating or Exporting Benchmark Sets

If you want to create new benchmark instances rather than only consume existing ones:

```bash
uv run lcn-chain-graph generate-family clinic_referral_chain --output-dir artifacts/generated/manual_family --instance-parameter num_stages=4 --instance-parameter team_size=4

uv run lcn-chain-graph generate-suite paper_scaling_directions --output-dir artifacts/generated/manual_suite

uv run lcn-chain-graph export-lcn-benchmark --suite-id paper_scaling_directions --output-dir artifacts/generated/manual_compat
```

To refresh the checked-in curated exports under `benchmarks/`:

```bash
bash scripts/export_repo_benchmarks.sh
```

That step is only necessary if you are maintaining the benchmark library itself. For ordinary experiments, you can work directly from the already checked-in sets.
