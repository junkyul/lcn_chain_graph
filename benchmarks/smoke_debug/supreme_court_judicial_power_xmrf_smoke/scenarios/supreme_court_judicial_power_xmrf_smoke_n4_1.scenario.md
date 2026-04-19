# Supreme Court Judicial Power Smoke Benchmark

Family ID: supreme_court_judicial_power_smoke
Instance Name: supreme_court_judicial_power_smoke_xmrf_point_seed0000
Seed: 0

## Narrative

A reduced data-backed sanity-check slice of the Supreme Court judicial-power benchmark that keeps the issue atom and an induced three-justice interaction component for downstream smoke tests.

## Structural Property

The issue atom remains an exogenous parent of every justice vote, while the smoke-test family keeps only the induced Rehnquist-Kennedy-Thomas undirected component as a lightweight downstream check.

## Instance Parameters

- parameter_source: xmrf
- variant: point

## Benchmark Controls

### Scope Policy

- scope_mode: reduced_smoke_three_justice
- scope_profile: smoke
- justice_count: 3
- justice_codes: WHRehnquist, AMKennedy, CThomas
- issue_atom: issue_judicial_power
### Source Policy

- source_mode: single_source
- parameter_source: xmrf
- graph_policy: requested_source_track
- verification_snapshot_required: True
### Uncertainty Policy

- representation: point_estimate
- variant: point
### Query Policy

- query_family: full_vote_patterns
- query_scope: reduced_smoke_three_justice
- query_count: 8
- complexity_label: unanimous_and_exactly_k_vote_patterns
- max_formula_atoms: 3

## Propositions

- issue_judicial_power: The Supreme Court case falls in the judicial power issue area.
- lib_kennedy: Justice Anthony Kennedy casts a liberal vote.
- lib_rehnquist: Chief Justice William Rehnquist casts a liberal vote.
- lib_thomas: Justice Clarence Thomas casts a liberal vote.

## Queries

- unanimous_liberal_given_judicial_power: P(lib_rehnquist and lib_kennedy and lib_thomas | issue_judicial_power)
  Probability of a unanimous liberal decision on the reduced smoke-test slice when the case is judicial power.
- unanimous_conservative_given_judicial_power: P(not lib_rehnquist and not lib_kennedy and not lib_thomas | issue_judicial_power)
  Probability of a unanimous conservative decision on the reduced smoke-test slice when the case is judicial power.
- exactly_two_liberal_given_judicial_power: P((lib_rehnquist and lib_kennedy and not lib_thomas) or (lib_rehnquist and not lib_kennedy and lib_thomas) or (not lib_rehnquist and lib_kennedy and lib_thomas) | issue_judicial_power)
  Probability of an exact 2-to-1 liberal split on the reduced smoke-test slice when the case is judicial power.
- exactly_one_liberal_given_judicial_power: P((lib_rehnquist and not lib_kennedy and not lib_thomas) or (not lib_rehnquist and lib_kennedy and not lib_thomas) or (not lib_rehnquist and not lib_kennedy and lib_thomas) | issue_judicial_power)
  Probability of an exact 2-to-1 conservative split on the reduced smoke-test slice when the case is judicial power.
- unanimous_liberal_given_other_issues: P(lib_rehnquist and lib_kennedy and lib_thomas | not issue_judicial_power)
  Probability of a unanimous liberal decision on the reduced smoke-test slice when the case is not judicial power.
- unanimous_conservative_given_other_issues: P(not lib_rehnquist and not lib_kennedy and not lib_thomas | not issue_judicial_power)
  Probability of a unanimous conservative decision on the reduced smoke-test slice when the case is not judicial power.
- exactly_two_liberal_given_other_issues: P((lib_rehnquist and lib_kennedy and not lib_thomas) or (lib_rehnquist and not lib_kennedy and lib_thomas) or (not lib_rehnquist and lib_kennedy and lib_thomas) | not issue_judicial_power)
  Probability of an exact 2-to-1 liberal split on the reduced smoke-test slice when the case is not judicial power.
- exactly_one_liberal_given_other_issues: P((lib_rehnquist and not lib_kennedy and not lib_thomas) or (not lib_rehnquist and lib_kennedy and not lib_thomas) or (not lib_rehnquist and not lib_kennedy and lib_thomas) | not issue_judicial_power)
  Probability of an exact 2-to-1 conservative split on the reduced smoke-test slice when the case is not judicial power.
