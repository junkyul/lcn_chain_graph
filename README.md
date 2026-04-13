# lcn_chain_graph

`lcn_chain_graph` is the first dedicated repository in this workspace for building chain-graph-aware tooling around Logical Credal Networks.

The immediate goal is not to solve every inference problem exactly. The goal is to create a codebase that can:

- generate chain graphs,
- turn chain graph structure into LCN structure and then into concrete LCN sentences,
- go in the reverse direction from an LCN specification to its derived structure,
- decompose an LCN when the derived structure is a chain graph,
- build inference skeletons that expose subproblems, message paths, and execution order even when no optimizer is attached yet.

## Project Scope

This repository starts with a structural layer rather than a full solver. It focuses on the objects that the current paper needs:

- chain graph generation,
- structure-to-LCN conversion,
- LCN-to-structure conversion,
- family-level decomposition of chain-graph LCNs,
- inference planning skeletons.

## Layout

- `docs/`: project notes and design documents
- `src/lcn_chain_graph/chain_graph.py`: mixed chain graph representation and validation
- `src/lcn_chain_graph/generator.py`: random chain graph generation
- `src/lcn_chain_graph/lcn.py`: LCN datamodel, parsing, serialization, structure derivation
- `src/lcn_chain_graph/converters.py`: graph-to-LCN and LCN-to-graph conversion
- `src/lcn_chain_graph/parameterization.py`: interval assignment policies for generated sentences
- `src/lcn_chain_graph/decomposition.py`: chain-graph decomposition of an LCN
- `src/lcn_chain_graph/inference_skeleton.py`: subproblem and message-structure planning
- `src/lcn_chain_graph/execution.py`: experimental execution hooks and execution summaries
- `src/lcn_chain_graph/cli.py`: small command-line entry points
- `tests/`: unit tests for the current structural functionality

## Install

```bash
uv venv --python 3.12 .venv
uv sync
```

This project targets Python 3.12 and uses a local `.venv` managed by `uv`.

For development tests:

```bash
uv run pytest
```

## Development Process

This repository uses phase-based test-driven development with explicit audits and demos.

Start a fresh implementation session with:

```bash
bash scripts/session_bootstrap.sh
```

The core repo-local process documents are:

- [docs/current_status.md](docs/current_status.md)
- [docs/phase-audits.md](docs/phase-audits.md)
- [docs/bug-report.md](docs/bug-report.md)
- [docs/development_process.md](docs/development_process.md)
- [docs/dev_roadmap.md](docs/dev_roadmap.md)

Current stable gate commands:

```bash
bash scripts/run_phase5_audit.sh
bash scripts/run_phase5_demo.sh
```

After a large cross-phase change, revalidate the whole repository with:

```bash
bash scripts/run_all_phase_audits.sh
bash scripts/run_all_phase_demos.sh
```

Those commands write summary artifacts under `artifacts/generated/revalidation/`.

Phase-transition documentation is verified with:

```bash
bash scripts/verify_phase_docs.sh 5
```

Continuous integration in [.github/workflows/ci.yml](.github/workflows/ci.yml) runs the current Phase 5 audit and demo scripts plus the Phase 5 transition-doc check on pushes to `main` and on pull requests.

The repository also has a separate cross-phase revalidation workflow in [.github/workflows/cross-phase-revalidation.yml](.github/workflows/cross-phase-revalidation.yml). It can be run manually from GitHub Actions and also runs on a weekly schedule to execute `scripts/run_all_phase_audits.sh` and `scripts/run_all_phase_demos.sh` and upload the revalidation summaries.

The benchmark library now includes fixed-size realistic templates, bounded-width scaling families, width-scaling families, and paper-oriented variants of both scaling patterns.

Phase 4 is now complete with a `codes/LCN`-friendly benchmark export adapter, a local export validator, a downstream parser-compatibility checker, and Ariel-only downstream guidance for current real-solver smoke tests.

Phase 5 is now complete with an experimental execution scaffold layered on top of decomposition and inference-skeleton artifacts. The closed boundary includes local subproblem assembly, dry-run execution summaries, a bounded truth-table execution hook for demo-scale structural validation, a scope-limited truth-table path that exposes skip behavior explicitly, and a generic Python-callable adapter for optional external hook integration without turning solver-backed execution into a hard dependency.

Generate a benchmark-family instance directory with the standard artifact layout:

```bash
uv run lcn-chain-graph generate-family alarm_response --output-dir artifacts/generated/manual_demo --seed 44
```

List the registered benchmark families:

```bash
uv run lcn-chain-graph list-families
```

Generate a small paper-ready suite that mixes realistic and scalable families:

```bash
uv run lcn-chain-graph generate-suite paper_ready_small --output-dir artifacts/generated/manual_suite
```

Generate a suite that contrasts the two scaling directions:

```bash
uv run lcn-chain-graph generate-suite benchmark_scaling_directions --output-dir artifacts/generated/manual_scaling_suite
```

Generate a paper-oriented suite that contrasts the same two scaling directions:

```bash
uv run lcn-chain-graph generate-suite paper_scaling_directions --output-dir artifacts/generated/manual_paper_scaling_suite
```

Emit a direct structural summary instead of inferring width and scope from raw decomposition JSON:

```bash
uv run lcn-chain-graph structural-report examples/demo_chain.lcn
```

Export a family or suite into a `codes/LCN`-friendly benchmark directory that contains `.lcn` files plus compatibility metadata:

```bash
uv run lcn-chain-graph export-lcn-benchmark --suite-id benchmark_scaling_directions --output-dir artifacts/generated/manual_compat
```

The repository also keeps a checked-in set of experiment-ready benchmark exports under `benchmarks/`.
Refresh that folder with:

```bash
bash scripts/export_repo_benchmarks.sh
```

The curated repo-owned benchmark sets are:

- `paper_ready_small`
- `maintenance_scaling`
- `benchmark_scaling_directions`
- `paper_scaling_directions`
- `supreme_court_judicial_power_variants`
- `supreme_court_judicial_power_dual_source_credal`
- `supreme_court_judicial_power_smoke`
- `supreme_court_judicial_power_xmrf_smoke`

For the Supreme Court family, the registry now also exposes a source-comparison suite that keeps the query set fixed while swapping the parameter source:

```bash
uv run lcn-chain-graph generate-suite supreme_court_judicial_power_source_variants --output-dir artifacts/generated/manual_supreme_court_sources
```

That suite compares the executed `hiton` source against a paper-aligned `xmrf` re-estimation path. The first `xmrf` load materializes cached artifacts under `artifacts/generated/supreme_court_sources/xmrf/` unless `LCN_CHAIN_GRAPH_SUPREME_COURT_XMRF_ARTIFACT_DIR` is set.

The Supreme Court registry also now exposes the first exported dual-source credal suite and a source-aligned reduced XMRF smoke slice:

```bash
uv run lcn-chain-graph generate-suite supreme_court_judicial_power_dual_source_credal --output-dir artifacts/generated/manual_supreme_court_dual_source
uv run lcn-chain-graph generate-suite supreme_court_judicial_power_xmrf_smoke --output-dir artifacts/generated/manual_supreme_court_xmrf_smoke
```

The dual-source credal suite fixes the logical benchmark, uses the union of the HITON and XMRF justice interaction graphs, and pools the two bootstrap tracks directly into released local intervals. The XMRF smoke suite keeps the reduced three-justice downstream sanity-check slice but swaps its parameter source to the paper-aligned XMRF path.

For downstream `codes/LCN` experiments, use the inner experiment mirror for a selected set as the `--input-dir`, for example:

```bash
bash scripts/run_lcn_experiment.sh benchmarks/benchmark_scaling_directions/benchmarks/benchmark_scaling_directions --benchmark benchmark_scaling_directions_repo
```

The export now also writes an experiment-ready mirror under `benchmarks/<benchmark-name>/`, so the exported directory can be used directly as the `--input-dir` source for `codes/LCN/experiments/run_experiment.py`.

```bash
bash scripts/run_lcn_experiment.sh artifacts/generated/manual_compat/benchmark_scaling_directions/benchmarks/benchmark_scaling_directions --benchmark benchmark_scaling_directions
```

The exported manifest now includes downstream algorithm guidance. When the wrapper finds that manifest and you did not pass `--algorithms` explicitly, it uses the manifest-recommended algorithm subset automatically. For the current Phase 4 slice, that standardizes on `ariel` for downstream runs because it is the published and currently stable algorithm in `codes/LCN`, while chain-graph validation and decomposition checks remain responsibilities of `lcn_chain_graph`.

The wrapper also sets `PYTHONPATH` for the sibling `codes/LCN` checkout, uses a temporary `uv` environment with the downstream Python dependencies, fails early if `ipopt` is not available on `PATH`, and refuses to reuse non-empty result JSONL files unless `--allow-resume` is passed explicitly.

Generated multi-atom component priors are now clamped to the participating singleton priors, so exported conjunction benchmarks remain internally coherent when downstream credal algorithms consume them.

Validate an exported benchmark locally, without relying on downstream solver behavior for chain-graph or decomposition checks:

```bash
uv run lcn-chain-graph validate-benchmark-export artifacts/generated/manual_compat/benchmark_scaling_directions
```

This local validator is the primary structural gate for Phase 4 exports. Downstream `ariel` runs remain a format and interoperability smoke test only.

Check those exported `.lcn` files against a downstream parser implementation. For a lightweight local smoke test, the repository includes a fixture under `tests/fixtures/fake_downstream_lcn`:

```bash
uv run lcn-chain-graph check-lcn-compatibility artifacts/generated/manual_compat/benchmark_scaling_directions --lcn-source-root tests/fixtures/fake_downstream_lcn
```

To check against the real sibling `codes/LCN` checkout without typing the temporary-environment command manually, use the wrapper script:

```bash
bash scripts/run_real_lcn_compatibility.sh artifacts/generated/manual_compat/benchmark_scaling_directions --output-json artifacts/generated/manual_compat/benchmark_scaling_directions.real_compatibility.json
```

The wrapper defaults to the sibling `../codes/LCN` checkout and uses a temporary `uv` environment with `networkx`. The equivalent explicit command is:

```bash
uv run --with networkx lcn-chain-graph check-lcn-compatibility artifacts/generated/manual_compat/benchmark_scaling_directions --lcn-source-root ../codes/LCN
```

## Quick Start

Generate a chain graph and scaffold an LCN from it:

```bash
lcn-chain-graph generate --num-nodes 8 --seed 7 --output-lcn examples/generated_demo.lcn
```

With `uv`, the equivalent command is:

```bash
uv run lcn-chain-graph generate --num-nodes 8 --seed 7 --output-lcn examples/generated_demo.lcn
```

Inspect an existing LCN file and derive its structure and chain decomposition:

```bash
uv run lcn-chain-graph inspect-lcn examples/demo_chain.lcn
```

Build an inference skeleton from an LCN without solving any optimization problem:

```bash
uv run lcn-chain-graph build-skeleton examples/demo_chain.lcn
```

Run the experimental execution scaffold on a small LCN and emit an execution summary:

```bash
uv run lcn-chain-graph experimental-execution examples/demo_chain.lcn --hook truth-table
```

Run the optional Python-callable execution adapter on the same LCN:

```bash
uv run lcn-chain-graph experimental-execution examples/demo_chain.lcn --hook python-callable --callable-path tests.fixtures.execution_adapters:counting_hook --hook-parameter note=demo
```

Report decomposition width and scope summaries for an LCN artifact:

```bash
uv run lcn-chain-graph structural-report examples/demo_chain.lcn
```

Verify an LCN problem end to end, including chain-graph validity, decomposition planning, sentence assignment checks, graph statistics, and exact small-model truth-table comparisons:

```bash
uv run lcn-chain-graph verify-problem examples/demo_chain.lcn
```

## Current Design Choices

- The chain graph layer treats chain components as connected components of the undirected subgraph.
- A graph is accepted as a chain graph when directed edges only connect different undirected components and the component-level directed graph is acyclic.
- Generated LCNs intentionally separate three concerns: atom-level priors, intra-component logical structure, and inter-component conditional links.
- The scaling library now supports two explicit directions: grow total variables while keeping the maximum family scope fixed, or grow the maximum family scope itself through a widening local coordination component.
- The current structure derivation is a practical skeleton aligned with the paper workflow, not yet a full reproduction of every subtle semantic detail from the LCN literature.

## Near-Term Extensions

- additional realistic benchmark families and larger benchmark suites,
- import/export adapters for existing `codes/LCN` assets,
- decomposition-aware experiment drivers,
- optional solver-backed local subproblem execution beyond the current experimental scaffold.
