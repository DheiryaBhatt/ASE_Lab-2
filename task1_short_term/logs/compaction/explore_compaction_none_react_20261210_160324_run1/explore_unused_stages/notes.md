## Compaction 1 (before step 4)
STATE: Ran `list_files(".")`; repository has `src/lumen/` and `tests/`. Searched Python sources for `@register` and tests for `get_stage|register(`, then searched tests for transform imports, stage construction, likely registry-name strings, and several suspicious aliases. The registry search found 51 decorator matches, but its output was truncated. Test search output was also truncated, so the complete unused-name set has not been established.

FACTS:
- `src/lumen/core/registry.py` documents that stages register with `@register("<name>")`.
- Confirmed registered names and test lookups: `clip_alt_score` in `src/lumen/transforms/clip_max_score.py` and `tests/unit/test_clip_max_score.py`; `default_alt_value` in `src/lumen/transforms/default_fill_value.py` and `tests/unit/test_default_fill_value.py`; `filter_alt_price` in `tests/unit/test_filter_eq_price.py`; `rename_alt_count` in `tests/unit/test_rename_count.py`.
- `tests/integration/test_pipeline_end_to_end.py` imports `lumen.transforms` (comment says this registers all stages) and imports `get_stage`; inspect its pipeline configuration to determine which names it uses.
- Other confirmed registry lookups include `clip_max_amount`, `clip_max_price`, `clip_max_weight`, `clip_min_count`, `clip_min_price`, `clip_min_score`, and `clip_min_value`, each in its corresponding unit test.
- The initial registry search also showed decorators for `clip_max_amount`, `clip_max_price`, `clip_max_score`, `clip_max_weight`, `clip_min_amount`, `clip_min_count`, `clip_min_price`, `clip_min_score`, `clip_min_value`, `default_fill_amount`, `default_alt_count`, `default_alt_value`, and `default_fill_weight`.

NEXT STEPS:
1. Retrieve the complete list of `@register("...")` names from all source files, including I/O stages.
2. Inspect every test under `tests/` for imported stage classes/modules, instantiated stages, and names passed to `get_stage` or used in pipeline configuration. The broad `lumen.transforms` import alone does not show that every registered stage is used.
3. Compare the complete registered-name set against the names used by tests, then return only the unused registry names as a list of strings.

LEARNINGS: Search outputs were truncated; use narrower searches or inspect files in batches. Do not infer usage solely from a test importing `lumen.transforms`, since that module registers all stages.

## Compaction 2 (before step 9)
STATE: Listed `src/lumen/` and `tests/`, searched for `@register(` in source, and searched tests for transform imports, `get_stage(...)`, and stage construction. The registry search returned 51 matches, including a documentation match in `src/lumen/core/registry.py`; its output was truncated. The test search returned 77 matches across 39 files; its output was also truncated. The complete unused-name set has not been established.

FACTS:
- `src/lumen/core/registry.py` documents the `@register("<name>")` decorator.
- Confirmed registry names with test lookups: `clip_alt_score`, `clip_max_amount`, `clip_max_price`, `clip_max_weight`, `clip_min_count`, `clip_min_price`, `clip_min_score`, `clip_min_value`, `default_alt_value`, `filter_alt_price`, and `rename_alt_count`.
- `tests/integration/test_pipeline_end_to_end.py` imports `lumen.transforms` with a comment that this registers all stages; determine which names its pipeline configuration uses.
- `src/lumen/transforms/clip_max_score.py` registers `clip_alt_score`; `src/lumen/transforms/default_fill_count.py` registers `default_alt_count`; `src/lumen/transforms/default_fill_value.py` registers `default_alt_value`.
- Confirmed registered names also include `clip_min_amount`, `default_fill_amount`, and `default_fill_weight`; whether tests use these has not been verified.
- `tests/` contains unit tests for only some of the stage modules listed under `src/lumen/transforms/`; the full registry and test-usage comparison remains to be done.

NEXT STEPS:
1. Retrieve every actual decorator argument from all source files, including `src/lumen/io_/`.
2. Inspect all tests for imported stage classes/modules, stage instantiations, `get_stage(...)` calls, and stage names in pipeline configurations.
3. Compare the complete registered-name set with test usage and return only names never used by any test, as a list of strings.

LEARNINGS: Search results were truncated, so retrieve them in smaller batches or inspect files directly. An import of `lumen.transforms` registers stages but does not itself show which stage names a test uses.

## Compaction 3 (before step 15)
STATE: Listed `src/lumen/` and `tests/`, searched for `@register(` in source, and searched tests for stage imports, `get_stage(...)`, and stage construction. The decorator search found 51 matches, including one documentation match, but its output was truncated. The test searches were also truncated, so the complete unused-name set has not been verified. Read `tests/integration/test_pipeline_end_to_end.py`; its tests import `lumen.transforms` but do not configure or instantiate individual stages.

FACTS:
- `src/lumen/core/registry.py` documents stage registration using `@register("<name>")`.
- Confirmed registered names that tests look up with `get_stage`: `clip_alt_score`, `clip_max_amount`, `clip_max_price`, `clip_max_weight`, `clip_min_count`, `clip_min_price`, `clip_min_score`, `clip_min_value`, `default_alt_value`, `filter_alt_price`, and `rename_alt_count`.
- Confirmed registered names whose test usage remains unverified: `clip_min_amount`, `default_fill_amount`, `default_alt_count`, and `default_fill_weight`.
- `tests/integration/test_pipeline_end_to_end.py` imports `lumen.transforms` to register all stages, but its tests only run a default pipeline and check that the registry is nonempty.
- `tests/` contains unit tests for only some stage modules; `tests/` has 49 files, including one integration test and the listed unit tests.
- The source stage files include `src/lumen/io_/csv_source.py`, `file_sink.py`, `json_source.py`, and `memory_sink.py`; their registered names and test usage still need checking.
- `tests/unit/test_drop_field_amount.py`, `test_drop_field_price.py`, and `test_drop_field_value.py` import their respective stage classes and look up `drop_field_amount`, `drop_field_price`, and `drop_field_value`. The search result for `test_drop_field_weight.py` was truncated.

NEXT STEPS:
1. Retrieve every actual decorator argument from `src/lumen/transforms/` and `src/lumen/io_/`, excluding the documentation match.
2. Check all tests for stage-specific imports, instantiations, and `get_stage(...)` lookups; also inspect any pipeline configuration for registered names.
3. Compare the complete registered-name set against test usage and return only names not used by any test, as a list of strings.

LEARNINGS: Search output limits truncated broad results. Use narrower searches or inspect source and test files in batches. Do not count `import lumen.transforms` alone as individual-stage usage; it imports/registers all stages but the integration tests do not exercise specific stage names.

## Compaction 4 (before step 22)
STATE: Listed `src/lumen/` and `tests/`, searched for `@register(` and for stage references in tests, and reviewed the integration test. The registration search found 51 matches, including one documentation match; its output was truncated. The test inventory and targeted searches suggest the unused-name candidates below, but the full decorator-to-test comparison has not yet been verified.

FACTS:
- `src/lumen/transforms/` contains 50 stage modules; `src/lumen/io_/` has no `@register(...)` matches.
- `tests/` has 49 files. Its unit-test filenames omit `clip_min_amount`, `default_fill_count`, `default_fill_weight`, `filter_eq_score`, `filter_eq_weight`, `filter_gt_score`, `scale_price`, `scale_weight`, and `to_text_count`.
- The corresponding likely unused registry names are `clip_min_amount`, `default_alt_count`, `default_fill_weight`, `filter_eq_score`, `filter_eq_weight`, `filter_gt_score`, `scale_price`, `scale_weight`, and `to_text_count`.
- `default_fill_count.py` registers the name `default_alt_count`.
- `tests/integration/test_pipeline_end_to_end.py` imports `lumen.transforms` to register stages, but its pipeline does not configure or instantiate specific stage names.
- Confirmed test lookups include `clip_alt_score`, `clip_max_amount`, `clip_max_price`, `clip_max_weight`, `clip_min_count`, `clip_min_price`, `clip_min_score`, `clip_min_value`, `default_alt_value`, `filter_alt_price`, and `rename_alt_count`.

NEXT STEPS:
1. Retrieve all 50 decorator arguments in manageable batches and verify the names corresponding to the candidate source modules.
2. Search all tests for those exact registry names, stage-class names, and module imports to rule out usage outside the corresponding unit-test filenames.
3. Return the verified unused registered names as a list of strings.

LEARNINGS: Broad search outputs were truncated. Use narrower searches or inspect source and test files in batches. Do not count `import lumen.transforms` alone as usage of every registered stage; it registers stages without exercising specific names.

## Compaction 5 (before step 26)
STATE: Listed `src/lumen/transforms/` and `tests/`, searched for `@register(...)`, and searched tests for candidate registry names and matching class names. There are 50 transform modules with registrations; `src/lumen/io_/` has no `@register(...)` matches. The full registration-search output was truncated, so not every registry name has been captured in this summary. The test inventory and targeted searches identify likely unused stages, but a complete registration-to-test comparison remains.

FACTS:
- `src/lumen/transforms/clip_min_amount.py` registers `clip_min_amount`; no corresponding test file appears in the `tests/unit/` inventory.
- `src/lumen/transforms/default_fill_count.py` registers `default_alt_count`; no corresponding test file appears in the `tests/unit/` inventory.
- `src/lumen/transforms/default_fill_weight.py` registers `default_fill_weight`; no corresponding test file appears in the `tests/unit/` inventory.
- `src/lumen/transforms/filter_eq_score.py` registers `filter_eq_score`; no corresponding test file appears in the `tests/unit/` inventory.
- `src/lumen/transforms/filter_eq_weight.py` registers `filter_eq_weight`; no corresponding test file appears in the `tests/unit/` inventory.
- `src/lumen/transforms/filter_gt_score.py` registers `filter_gt_score`; no corresponding test file appears in the `tests/unit/` inventory.
- `src/lumen/transforms/scale_price.py` registers `scale_price`; no corresponding test file appears in the `tests/unit/` inventory.
- `src/lumen/transforms/scale_weight.py` registers `scale_weight`; no corresponding test file appears in the `tests/unit/` inventory.
- `src/lumen/transforms/to_text_count.py` registers `to_text_count`; no corresponding test file appears in the `tests/unit/` inventory.
- A targeted search across `tests/**/*` for these candidate names found only `default_fill_amount` matches, in `tests/unit/test_default_fill_amount.py`; its stage is used and registered as `default_fill_amount`.
- Other non-obvious registry aliases seen in the decorator results include `clip_alt_score` (from `clip_max_score.py`) and `default_alt_value` (from `default_fill_value.py`); tests use these aliases. `default_fill_count.py` uses the alias `default_alt_count`.
- `tests/integration/test_pipeline_end_to_end.py` imports `lumen.transforms` to register stages but does not configure or instantiate individual stages; importing that package alone is not evidence that each stage is used.
- Unit tests exist for the other stage modules listed in `src/lumen/transforms/`; examples confirmed include `clip_max_score`, `default_fill_amount`, and the drop-field stages.

NEXT STEPS:
1. Retrieve the complete `@register("...")` list from `src/lumen/transforms/*.py` in smaller batches, recording exact decorator names, especially aliases.
2. Search all of `tests/` for each registered name, its stage class/module, and `get_stage(...)` usage; inspect pipeline configurations where relevant.
3. Verify whether the nine candidate names above have any test usage beyond their absent unit-test filenames.
4. Return the exact unused registry names as a list of strings.

LEARNINGS: Broad search outputs were truncated. Use smaller batches for registration results. Test filenames are a useful inventory but not definitive: tests may import or look up stages indirectly. Do not count the integration test’s package-wide `lumen.transforms` import as use of each individual stage.

## Compaction 6 (before step 30)
STATE: Listed `src/lumen/transforms/` and `tests/`. Searched source for `@register` and tests for stage references. The decorator search found 50 registrations across 50 transform files; its output was truncated. Read the integration-test references in earlier work: `tests/integration/test_pipeline_end_to_end.py` imports `lumen.transforms` to register stages but does not exercise individual stages. The complete registered-name-to-test-usage comparison is not yet verified.

FACTS:
- `src/lumen/transforms/` contains 50 stage modules; the `tests/` inventory has 49 files.
- `src/lumen/io_/` has no `@register(...)` matches.
- Registered-name aliases confirmed: `clip_max_score.py` registers `clip_alt_score`; `default_fill_count.py` registers `default_alt_count`; `default_fill_value.py` registers `default_alt_value`.
- A targeted search for these exact names in tests returned no matches: `clip_min_amount`, `default_alt_count`, `default_fill_weight`, `filter_eq_score`, `filter_eq_weight`, `filter_gt_score`, `scale_price`, `scale_weight`, `to_text_count`.
- Comparing stage modules with the test-file inventory suggests these additional unused candidates: `scale_amount`. The missing stage-specific test files are for `clip_min_amount`, `default_fill_count`, `default_fill_weight`, `filter_eq_score`, `filter_eq_weight`, `filter_gt_score`, `scale_amount`, `scale_price`, `scale_weight`, and `to_text_count`.
- Confirmed test lookups include `clip_alt_score`, `clip_max_amount`, `clip_max_price`, `clip_max_weight`, `clip_min_count`, `clip_min_price`, `clip_min_score`, `clip_min_value`, `default_alt_value`, `filter_alt_price`, and `rename_alt_count`.
- Tests for `drop_field_amount`, `drop_field_price`, and `drop_field_value` import their stage classes and look up corresponding names; earlier searches also found `drop_field_weight` test coverage.
- `tests/` includes stage-specific tests for all listed clip-max stages; clip-min stages except amount; default-fill amount and value; all drop-field stages; filter-eq amount and price; filter-gt amount, price, and value; all offset, rename, round-to, and tag stages; scale count and value; and to-text amount, price, and weight.

NEXT STEPS:
1. Retrieve all actual decorator arguments from `src/lumen/transforms/` in smaller batches, to avoid truncated output.
2. Search all tests for each candidate by module/class import, instantiation, and `get_stage(...)` lookup; inspect pipeline configurations too.
3. Compare the verified registered names with verified test usage and return the unused names as a list of strings.

LEARNINGS: Broad search results are truncated. Use narrow searches or inspect files in batches. Do not treat `import lumen.transforms` alone as usage of each registered stage. Missing test filenames and absent exact-name matches are strong leads, but verify possible imports or instantiations under class names before finalizing.
