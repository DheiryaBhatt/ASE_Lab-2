## Compaction 1 (before step 4)
STATE: Read `project.toml`, `src/lumen/core/config.py`, and searched Python files for config access patterns. The literal `.get("...")` search found reads for all three `pipeline` keys, `io.csv_delimiter`, `io.encoding`, both `validation` keys, and all three `lint` keys. Tests also reference `pipeline.batch_size` and a nonexistent fallback key.

FACTS:
- `project.toml` defines 15 dotted keys under `[lumen]`.
- Keys read by code include `pipeline.batch_size`, `pipeline.fail_fast`, `pipeline.default_stages`, `io.csv_delimiter`, `io.encoding`, `lint.forbid_print`, `lint.require_docstrings`, `lint.max_line_length`, `validation.strict`, and `validation.max_errors`.
- Candidate unread keys: `io.null_marker`, `legacy.coerce_enabled`, `reporting.format`, `reporting.destination`, `telemetry.endpoint`.

NEXT STEPS: Return the five candidate unread keys as a list of strings. If desired, make a final targeted search for those names across `src/`, `tools/`, and `tests/`.

LEARNINGS: Searching literal `.get("...")` calls surfaced the config reads. Avoid treating the config loader’s `.get("lumen")` as a read of a dotted config key.
