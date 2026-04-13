# Artifact Outputs

Generated audit and demo outputs belong under `artifacts/generated/`.

Conventions:

- `artifacts/generated/phase1/` stores Phase-1 audit and demo outputs,
- `artifacts/generated/phase2/` stores Phase-2 audit and demo outputs,
- `artifacts/generated/phase3/` stores Phase-3 audit and demo outputs,
- `artifacts/generated/phase4/` stores Phase-4 audit and demo outputs,
- `artifacts/generated/phase5/` stores Phase-5 audit and demo outputs,
- `artifacts/generated/revalidation/` stores cross-phase revalidation summaries,
- later phases should continue using the matching `artifacts/generated/phase<N>/` convention,
- generated files should be reproducible from the scripts in `scripts/` and do not need to be committed.

The repository keeps the generation procedures and source fixtures under version control, while the generated outputs can be regenerated on demand.
