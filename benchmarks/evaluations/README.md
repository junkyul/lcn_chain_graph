# Benchmark Evaluations

This folder groups the tracked algorithm execution outputs under `results/` by benchmark id.

Layout:

- `main_release/`, `supplemental_reference/`, `smoke_debug/`: runs for checked-in benchmark bundles.
- `ad_hoc/`: experimental or non-library runs that do not map to a checked-in benchmark bundle.
- Each benchmark folder contains copied `*.jsonl` result files under `runs/<run-name>/` plus JSON and Markdown summaries.

Refresh this catalog with:

```bash
bash scripts/refresh_repo_evaluations.sh
```

## Main Release

| Benchmark | Runs | Algorithms | Status Counts |
| --- | ---: | --- | --- |
| [benchmark_scaling_directions](main_release/benchmark_scaling_directions/README.md) | 2 | ariel, ibp | ok=6 |
| [paper_scaling_directions](main_release/paper_scaling_directions/README.md) | 2 | ariel, ibp | ok=2 |
| [supreme_court_judicial_power_credal_source_comparison](main_release/supreme_court_judicial_power_credal_source_comparison/README.md) | 1 | ariel | ok=2, timeout=1 |
| [supreme_court_judicial_power_dual_source_credal](main_release/supreme_court_judicial_power_dual_source_credal/README.md) | 3 | ariel | ok=1, timeout=1 |
| [supreme_court_judicial_power_release_comparison](main_release/supreme_court_judicial_power_release_comparison/README.md) | 2 | ariel | ok=4, timeout=2 |
| [supreme_court_judicial_power_source_variants](main_release/supreme_court_judicial_power_source_variants/README.md) | 1 | ariel | ok=2 |

## Supplemental Reference

| Benchmark | Runs | Algorithms | Status Counts |
| --- | ---: | --- | --- |
| [supreme_court_judicial_power_variants](supplemental_reference/supreme_court_judicial_power_variants/README.md) | 7 | ariel, ibp | ok=4, timeout=1 |

## Smoke Debug

| Benchmark | Runs | Algorithms | Status Counts |
| --- | ---: | --- | --- |
| [supreme_court_judicial_power_smoke](smoke_debug/supreme_court_judicial_power_smoke/README.md) | 11 | approxlp, ariel, ccte, ccte_cm, ccte_cp, ccte_e, ibp, ijgp, ijgp_cm, ijgp_cp, ijgp_e | error=26, ok=13 |
| [supreme_court_judicial_power_xmrf_smoke](smoke_debug/supreme_court_judicial_power_xmrf_smoke/README.md) | 2 | ariel | ok=2 |

## Ad Hoc

| Benchmark | Runs | Algorithms | Status Counts |
| --- | ---: | --- | --- |
| [manual_alarm_all](ad_hoc/manual_alarm_all/README.md) | 1 | approxlp | ok=1 |

