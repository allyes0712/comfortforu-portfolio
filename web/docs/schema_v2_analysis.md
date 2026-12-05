# Schema v2 repository analysis

## Existing implementation and roles

| Area | File | Current role |
|---|---|---|
| v1 schema/parser/normalization | `AI/finetuning/src/worry_model/schema.py` | 16 emotion, 13 situation, 9 solution, global behavior; CSV normalization and model response parsing |
| v1 prompt | `AI/finetuning/src/worry_model/prompting.py` | One combined case/emotion/situation/solution/behavior prompt and training example formatter |
| v1 preprocessing/validation | `AI/finetuning/src/worry_model/data.py` | Required CSV columns, normalization, validation, training dataset creation |
| v1 evaluation | `AI/finetuning/src/worry_model/metrics.py`, `AI/finetuning/evaluate.py` | Multi-label F1, solution/behavior accuracy, format and case similarity |
| Earlier label experiments | `AI/data_pipeline/label_extraction/tools/` | Ollama/LangChain prompt variants and model comparisons; not imported by the current finetuning CLI |
| Earlier evaluation experiments | `AI/data_pipeline/evaluate/` | LLM Judge, label metrics, notebook comparisons |
| Analysis data | `AI/data/processed/training_worries_4409.csv` | 4,409 v1 case/emotion/situation/solution/behavior rows |
| Action data | `AI/finetuning/5000_worry_action_only_labeled.json` | 4,409 action recommendation rows |

The source action-generation prompt and schema are not present. The action placeholder script is empty. Actual action objects use `action`, `target`, and `reason`; `action` contains `SUPPORT` or `RESTRICT`.

## Implemented v2 files

- `AI/finetuning/src/worry_model/schema_v1.py`: explicit v1 compatibility import
- `AI/finetuning/src/worry_model/schema_v2.py`: enums, strict understanding/intervention validators and parsers
- `AI/finetuning/src/worry_model/prompts_v2.py`: separate understanding and intervention prompts
- `AI/finetuning/src/worry_model/pipeline.py`: runtime v1/v2 prompt and parser selection
- `AI/finetuning/src/worry_model/metrics_v2.py`: reviewed v2 understanding/intervention classification metrics
- `AI/finetuning/src/worry_model/migration_v2.py`: deterministic mappings and unresolved migration candidates
- `AI/data_pipeline/label_extraction/tools/run_schema_pipeline.py`: one-record Ollama generation/validation CLI
- `AI/data_pipeline/label_extraction/tools/migrate_v1_to_v2.py`: CSV + action JSON migration CLI
- `AI/data_pipeline/evaluate/schema_v2_statistics.py`: v1/migration/dependency statistics
- `AI/data_pipeline/evaluate/sample_schema_v2_calibration.py`: boundary-focused calibration sampler
- `AI/finetuning/tests/test_schema_v2.py`
- `AI/finetuning/tests/test_migration_v2.py`
- `AI/finetuning/tests/test_pipeline_versions.py`
- `docs/schema_v2.md`

## v1 to v2 differences

| v1 | v2 |
|---|---|
| Combined analysis output | Understanding and intervention outputs are separate |
| `case` | `summary` |
| emotion/situation lists of 1-2 | required primary + nullable secondary |
| solution in analysis | exactly one support strategy in intervention |
| global behavior | removed |
| action `action`/`mode` SUPPORT/RESTRICT | removed |
| one global STOP/START/KEEP/CHANGE | independent direction on every action |
| `실패/좌절` | `실패/미달` |

## Deterministic fields

- `case` to `summary`
- situation rename
- 9-to-7 support strategy mapping
- known action target casing variants
- a single v1 emotion/situation label to primary with null secondary
- two v1 labels retained in order only as a migration candidate with a semantic-priority warning

## Fields requiring relabeling

- 8,666 action directions: no deterministic mapping from SUPPORT/RESTRICT or global behavior
- semantic primary/secondary review for 4,342 emotion double-label rows
- semantic primary/secondary review for 4,313 situation double-label rows
- 3 `SNS` targets
- any future row with unknown support/target values

All 4,409 migration candidates have at least one unresolved action direction, so none are automatically promoted to final v2 training data.

## Dataset statistics

### Alignment

- analysis rows: 4,409
- action rows: 4,409
- aligned emotion/situation match: 4,409
- exact worry text match: 4,365
- action-side cleaned worry text differences: 44

### Emotion and situation cardinality

| Field | Single | Double |
|---|---:|---:|
| Emotion | 67 (1.5196%) | 4,342 (98.4804%) |
| Situation | 96 (2.1774%) | 4,313 (97.8226%) |

This confirms that the old prompt/data nearly always filled both slots and that v1 order cannot safely be treated as a reviewed primary label.

### Support strategy 9 to 7 mapping

| v1 | Count | v2 |
|---|---:|---|
| Self-Acceptance | 2,707 | SELF_ACCEPTANCE |
| Psychological Relief | 1,003 | PSYCHOLOGICAL_RELIEF |
| Perspective Shift | 528 | PERSPECTIVE_SHIFT |
| Emotional Validation | 87 | EMOTIONAL_VALIDATION |
| Isolation Relief | 67 | SOCIAL_CONNECTION |
| Hope Induction | 17 | HOPE_MOTIVATION |
| Motivation | 0 | HOPE_MOTIVATION |
| Normative Guidance | 0 | GROUNDING_GUIDANCE |
| Reality Check | 0 | GROUNDING_GUIDANCE |

All observed support values map deterministically. `GROUNDING_GUIDANCE` has no legacy examples and will need newly reviewed data.

### Behavior and action

- global behavior: CHANGE 3,193; STOP 1,000; START 163; KEEP 53
- actions: 8,666 total
- action count: 1 action in 152 samples; 2 actions in 4,257 samples
- legacy mode: SUPPORT 8,301; RESTRICT 365
- unresolved target: SNS 3

After deterministic casing normalization, the largest target counts are PLANNING 1,857, RECORDING 1,593, SMALL_ACCOMPLISHMENT 1,527, CONTENTS 1,351, COMMUNICATION 1,253, and ACTIVITY 907.

## Dependency analysis

| Pair | Cramer's V | NMI | Interpretation |
|---|---:|---:|---|
| mapped support strategy × global behavior | 0.569541 | 0.477778 | substantial dependence in the old combined analysis labels |
| action mode × global behavior | 0.102564 | 0.015255 | very weak; mode does not recover global behavior/direction |
| action mode × normalized target | 0.460186 | 0.065909 | mode is concentrated in a few targets, but class imbalance leaves little normalized shared information |

The mode/target contingency shows that RESTRICT is mostly COMMUNICATION (250), CONTENTS (78), and CONSUMPTION (33), while SUPPORT dominates all targets. This is useful for calibration, but it is not a valid deterministic direction mapping.

## Calibration set

`AI/data/experiments/schema_v2/calibration_candidates_400.csv` contains 400 unique rows selected with seed 3407. Sampling uses round-robin coverage across the requested emotion and situation label-pair boundaries plus support-boundary text heuristics. Every selected row has old double labels and therefore needs primary review. `selection_reason` records every trigger for each row.

## Tests

The full finetuning unit suite currently contains 25 tests and passes. Added coverage includes:

- null secondary accepted
- duplicate primary/secondary rejected
- unknown labels rejected
- all requested situation/support/target mappings
- SNS left unresolved
- behavior and SUPPORT/RESTRICT not copied to direction
- legacy mode rejected by final v2 intervention validation
- v1 prompt/parser remains selectable
- v2 prompt separation and intervention input validation
- separate primary/secondary metrics and order-independent action direction/target matching

## Open design issues

1. Decide whether the 44 cleaned action-side worries or the analysis-side original texts become the canonical relabel source.
2. Define annotation guidance for splitting a legacy reason that contains more than one behavioral instruction into separate v2 actions.
3. Confirm the current 1-2 action limit after reviewing calibration examples; it was retained because every existing row has one or two actions.
4. Create reviewed examples for `GROUNDING_GUIDANCE`, which has zero legacy instances.
5. Calibrate how strong a second signal must be before secondary is non-null.
6. Define a separate safety/escalation policy for high-risk worries; it is not encoded in the current taxonomies.
7. Choose a semantic metric or review protocol for summary quality; exact string matching is intentionally not used.
