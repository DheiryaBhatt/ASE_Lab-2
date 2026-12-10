## Compaction 1 (before step 4)
STATE: Read `project.toml`, `src/lumen/core/config.py`, `tools/lint.py`, and `src/lumen/validation/rules.py`. Searched Python files for config access and for the config key names. The searches showed direct reads in pipeline, CSV/JSON sources, validation rules, and the custom linter; one broad search result was truncated.

FACTS:
- `project.toml` defines these `[lumen]` keys: `pipeline.batch_size`, `pipeline.fail_fast`, `pipeline.default_stages`, `io.csv_delimiter`, `io.encoding`, `io.null_marker`, `lint.forbid_print`, `lint.require_docstrings`, `lint.max_line_length`, `validation.strict`, `validation.max_errors`, `legacy.coerce_enabled`, `reporting.format`, `reporting.destination`, `telemetry.endpoint`.
- Direct reads found: `pipeline.batch_size`, `pipeline.fail_fast`, `pipeline.default_stages`, `io.csv_delimiter`, `io.encoding`, `lint.forbid_print`, `lint.require_docstrings`, `lint.max_line_length`, `validation.strict`, `validation.max_errors`.
- Candidate unread keys: `io.null_marker`, `legacy.coerce_enabled`, `reporting.format`, `reporting.destination`, `telemetry.endpoint`.

NEXT STEPS: Verify candidate keys are not read elsewhere in `src/`, `tools/`, or `tests/` (including indirect or dynamically constructed lookups). Then answer with the unread dotted keys as a list of strings.

LEARNINGS: Searching for `get_config().get` and `config.get(` quickly finds direct dotted-key reads. Broad searches can be truncated; check candidate key names with targeted searches and inspect results across all requested directories.
