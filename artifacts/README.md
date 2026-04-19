# Artifact Outputs

Generated outputs belong under `artifacts/generated/`.

Conventions:

- use descriptive subdirectories under `artifacts/generated/` for local exports, validation reports, and analysis outputs,
- generated files should be reproducible from the scripts in `scripts/` and do not need to be committed.

The repository keeps the generation procedures and source fixtures under version control, while the generated outputs can be regenerated on demand.
