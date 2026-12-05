# Worry analysis and intervention schema v2

## Scope

v2 separates understanding from intervention while preserving the current v1 training and evaluation path. The 4,409 existing rows are not overwritten or treated as semantically relabeled data.

The maintained v1 implementation remains in `AI/finetuning/src/worry_model/schema.py`; `schema_v1.py` is an explicit compatibility import. The new implementation is in `schema_v2.py`, `prompts_v2.py`, `pipeline.py`, and `migration_v2.py`.

## Pipeline

```text
original worry
  └─ Understanding adapter
       └─ summary + emotion + situation
            └─ Intervention adapter
                 └─ support_strategy + per-action direction/target/reason
```

### Understanding

```json
{
  "summary": "사용자가 밝힌 사실과 갈등을 1-3문장으로 객관적으로 재구성",
  "emotion": {
    "primary": "압박감",
    "secondary": null
  },
  "situation": {
    "primary": "과업/성취",
    "secondary": null
  }
}
```

`primary` is required. `secondary` is used only for a distinct, sufficiently strong second signal; otherwise it is `null`. Identical primary and secondary labels are invalid.

Emotion keeps the existing 16 labels. Situation keeps 13 labels and renames `실패/좌절` to `실패/미달`.

### Situation primary / secondary 원칙

- `primary`: 사용자가 지금 이 고민을 하게 된 가장 중심적인 사건, 관계, 상태 또는 문제 축 하나를 선택한다. 다른 라벨도 관련되더라도 “왜 지금 이 고민을 하는가”를 가장 직접적으로 설명해야 한다.
- `secondary`: primary와 명확히 구분되는 두 번째 문제 축이 고민의 중요한 부분일 때만 선택한다. 단순한 배경이나 primary의 결과적 영향은 선택하지 않는다.
- secondary를 제거했을 때 중요한 독립 축이 사라지는 경우에만 사용하며, 애매하면 `null`이다.
- primary와 secondary가 동일하면 invalid다.

### Situation taxonomy

#### `실패/미달`

시험, 지원, 심사, 평가, 도전, 목표처럼 결과가 명확한 사건에서 기대한 기준에 미치지 못하거나 탈락·불합격·거절·실패한 **이미 발생한 결과 사건**이 직접적인 촉발점인 문제다.

- 포함: 시험 불합격, 채용·지원·공모전 탈락, 목표 수치·평가 기준 미달
- `과업/성취`와의 경계: 결과가 이미 나왔고 실패 결과 자체가 핵심이면 `실패/미달`, 아직 준비·실행·성과 관리 중이면 `과업/성취`다.
- 명시적인 실패 결과가 직접적인 계기라면 `과업/성취`보다 `실패/미달`을 primary로 우선한다.

#### `연애/사랑`

연인, 배우자, 호감 대상과의 애정, 친밀감, 정서적 거리, 관계 형성·유지·갈등·이별처럼 로맨틱 관계 자체가 핵심인 문제다.

- 포함: 짝사랑, 썸, 연애 갈등, 연인·배우자와의 거리감, 애정 표현, 이별, 관계 지속 여부
- `가족`과의 경계: 배우자와의 애정·친밀감이 핵심이면 `연애/사랑`, 양육·돌봄·가사·부양·가족 역할과 책임이 핵심이면 `가족`이다.
- 배우자가 등장한다고 자동으로 `가족`을 선택하지 않는다.

#### `가족`

부모, 자녀, 형제자매, 배우자 등 가족 구성원과의 가정생활, 돌봄, 양육, 부양, 역할, 책임, 세대 갈등이 핵심인 문제다. 배우자 문제라도 가사·육아·가족 책임이 중심이면 `가족`이다.

#### `친구/지인`

친구, 동료, 선후배, 이웃, 동호회 구성원 등 구체적인 비가족·비연애 관계의 갈등, 소외, 거리감, 비교, 관계 유지가 핵심인 문제다.

- `사회/세상`과의 경계: 구체적인 사람 또는 집단과의 관계가 중심이면 `친구/지인`, 특정 개인보다 제도·문화·구조·사회 분위기가 중심이면 `사회/세상`이다.

#### `사회/세상`

개인 간 관계를 넘어 사회 제도, 경쟁 구조, 차별, 불평등, 조직·세대 문화, 기술 변화, 경제·사회 분위기 같은 구조적 환경이 핵심 원인인 문제다.

- `친구/지인`과의 경계: 특정 사람과의 갈등이면 `친구/지인`, 그 사람이 속한 구조나 문화 자체가 문제면 `사회/세상`이다.
- `도전/변화`와의 경계: 외부 사회 구조가 핵심이면 `사회/세상`, 새 역할·환경에 적응하는 개인적 전환이 핵심이면 `도전/변화`다.

#### `돈/경제`

수입, 지출, 부채, 생활비, 주거비, 저축, 소비, 경제적 안정, 생계 기반 등 금전 자체가 핵심인 문제다. 다른 목표를 위한 돈이 등장하더라도 현재의 직접적인 제약이 경제 문제면 primary로 선택할 수 있다.

#### `건강/신체`

질병, 통증, 수면, 피로, 체력, 외모, 신체 변화, 정신건강 증상 등 몸과 건강 상태 자체가 핵심인 문제다.

- `과업/성취`와의 경계: 건강 때문에 일을 못 하더라도 증상과 건강 상태가 중심이면 `건강/신체`, 업무량과 수행 과정이 중심이면 `과업/성취`다.

#### `도전/변화`

새로운 환경, 역할, 진로, 직업, 거주지, 관계 방식으로 이동하거나 전환하는 과정의 적응과 불확실성이 핵심인 문제다.

- 포함: 이직, 커리어 전환, 독립, 이사, 새 역할, 새 분야 진입, 퇴직 이후 새 생활 준비
- `과업/성취`와의 경계: 새로운 상태로의 전환 자체가 핵심이면 `도전/변화`, 현재 해야 하는 업무·목표 수행이 핵심이면 `과업/성취`다.
- `자아`와의 경계: 원하는 방향은 알지만 옮기는 것이 두려우면 `도전/변화`, 무엇을 원하는지 모르는 것이 핵심이면 `자아`다.

#### `상실`

죽음, 확정된 이별, 관계 단절, 중요한 대상·기회·역할·소속의 소멸처럼 이미 발생한 **잃음**과 그 이후의 빈자리·애도·적응이 핵심인 문제다.

- 중요한 대상이나 관계를 이미 잃은 상태가 명확해야 한다.
- 관계가 나쁘거나 멀어질 가능성만 있다면 `연애/사랑`, `가족`, `친구/지인`을 먼저 검토한다.
- 별거나 이혼처럼 맥락이 겹칠 때는 확정된 잃음 이후의 빈자리인지, 현재 관계 회복·역할 문제가 중심인지 판단한다.

#### `시간/나이`

시간이 지나고 있다는 사실, 나이와 생애 단계, 늦었다는 인식, 시간 부족, 기회를 놓칠 것 같은 시간적 압박 자체가 핵심인 문제다.

- `과업/성취`와의 경계: 나이, 늦었다는 감각, 지나간 시간, 삶의 속도 자체가 중심이면 `시간/나이`; 마감, 업무량, 수행 일정이 중심이면 `과업/성취`다.

#### `자아`

자기 가치, 정체성, 삶의 의미, 가치관, 자신이 원하는 삶, “나는 누구인가/무엇을 원하는가”처럼 자기 자신과 삶의 방향 자체가 핵심인 문제다.

- `과업/성취`와의 경계: 무엇을 원하는지 모르거나 자기 가치·정체성이 핵심이면 `자아`, 목표는 있지만 실행과 성과가 어려우면 `과업/성취`다.
- 명확한 실패 사건 때문에 자기 가치가 흔들렸다면 `실패/미달` primary와 `자아` secondary가 가능하다.

#### `과업/성취`

학업, 업무, 취업 준비, 프로젝트, 성과, 생산성, 목표 실행처럼 해야 할 일의 수행과 성취 과정 자체가 핵심인 문제다.

- 결과가 실패로 확정되었으면 `실패/미달`
- 새로운 상태로의 전환 자체가 핵심이면 `도전/변화`
- 장기간 누적된 소진 자체가 핵심이면 `슬럼프/번아웃`
- 원하는 삶이나 정체성을 모르면 `자아`
- 나이와 시간의 흐름 자체가 핵심이면 `시간/나이`

#### `슬럼프/번아웃`

장기간 반복된 부담, 과로, 긴장으로 에너지, 의욕, 집중력, 정서적 여력이 지속적으로 소진된 상태가 핵심인 문제다. 오늘 하루의 피로나 일시적인 의욕 저하는 포함하지 않는다.

- `과업/성취`와의 경계: 해야 할 일이 어렵거나 잘 되지 않으면 `과업/성취`, 누적 부담으로 수행 능력과 에너지 자체가 고갈됐으면 `슬럼프/번아웃`이다.
- `건강/신체`와의 경계: 신체 증상·질환 자체가 중심이면 `건강/신체`, 장기간 업무·생활 부담으로 의욕·집중력·정서적 에너지가 소진된 것이 중심이면 `슬럼프/번아웃`이다.

### Situation 판단 순서

1. 현재 고민을 직접 촉발한 사건 또는 상태를 찾는다.
2. 구체적인 실패 결과나 상실이 이미 발생했는지 확인한다.
3. 관계 문제는 로맨틱 친밀감, 가족 역할, 비가족 관계, 구조·문화 중 어느 축이 중심인지 구분한다.
4. 일·진로 문제는 실패 결과, 실행·성과, 새로운 전환, 정체성·방향, 장기간 소진, 나이·시간 흐름 중 직접적인 중심축을 고른다.
5. 돈이나 건강 상태 자체가 직접적인 제약이면 각각 `돈/경제`, `건강/신체`를 우선 검토한다.
6. 중요한 대상을 이미 잃은 뒤의 빈자리 자체가 핵심일 때만 `상실`을 선택한다.
7. 독립된 두 번째 문제 축이 실제로 중요할 때만 secondary를 선택하고, 단순 배경이나 결과적 감정이면 `null`로 둔다.

### Intervention

```json
{
  "support_strategy": "PSYCHOLOGICAL_RELIEF",
  "actions": [
    {
      "direction": "CHANGE",
      "target": "PLANNING",
      "reason": "목표는 유지하되 현재 감당할 수 있는 범위로 계획의 강도를 조정한다."
    }
  ]
}
```

Exactly one support strategy is selected:

- `EMOTIONAL_VALIDATION`
- `SELF_ACCEPTANCE`
- `PSYCHOLOGICAL_RELIEF`
- `PERSPECTIVE_SHIFT`
- `GROUNDING_GUIDANCE`
- `HOPE_MOTIVATION`
- `SOCIAL_CONNECTION`

Each of 1-2 actions independently selects a direction (`STOP`, `START`, `KEEP`, `CHANGE`) and a target:

- `CONSUMPTION`
- `CONTENTS`
- `COMMUNICATION`
- `RECORDING`
- `ACTIVITY`
- `SMALL_ACCOMPLISHMENT`
- `PLANNING`
- `ROUTINE`

There is no global `behavior_direction`, and v2 actions do not contain `mode` or the legacy `action` field.

## Deterministic migration

The following transformations are deterministic:

| v1 | v2 |
|---|---|
| `case` | `summary` |
| `실패/좌절` | `실패/미달` |
| Motivation, Hope Induction | `HOPE_MOTIVATION` |
| Normative Guidance, Reality Check | `GROUNDING_GUIDANCE` |
| Isolation Relief | `SOCIAL_CONNECTION` |
| Perspective Shift | `PERSPECTIVE_SHIFT` |
| Psychological Relief | `PSYCHOLOGICAL_RELIEF` |
| Self-Acceptance | `SELF_ACCEPTANCE` |
| Emotional Validation | `EMOTIONAL_VALIDATION` |
| Activity, Planning, Communication, Recording, Small_Accomplishment | uppercase target equivalents |

For one-label emotion/situation rows, the label becomes `primary` and `secondary` is `null`. For two-label rows, order is retained only as a migration candidate; it is explicitly flagged because the old order does not prove semantic priority.

The following are not migrated automatically:

- global v1 `behavior` to action direction
- legacy action `action`/`mode` (`SUPPORT`, `RESTRICT`) to direction
- `SNS` to a v2 target without sufficient context
- semantic choice of the true primary among two v1 labels

Migration output uses `schema_version: v2-migration-candidate`, nullable unresolved fields, warnings, and legacy metadata. It is not final v2 training data until reviewed.

## Commands

Validate or generate one v2 response through Ollama:

```bash
python AI/data_pipeline/label_extraction/tools/run_schema_pipeline.py \
  --schema-version v2 \
  --task understanding \
  --worry "취업 준비가 길어지면서 점점 자신이 없어진다." \
  --model qwen3:30b
```

Run migration analysis without writing migrated rows:

```bash
python AI/data_pipeline/label_extraction/tools/migrate_v1_to_v2.py
```

Write explicit migration candidates only when needed:

```bash
python AI/data_pipeline/label_extraction/tools/migrate_v1_to_v2.py \
  --output AI/data/experiments/schema_v2/migration_candidates.jsonl \
  --report AI/data/experiments/schema_v2/migration_report.json
```

Generate statistics and a 400-row calibration candidate set:

```bash
python AI/data_pipeline/evaluate/schema_v2_statistics.py \
  --output AI/data/experiments/schema_v2/statistics.json

python AI/data_pipeline/evaluate/sample_schema_v2_calibration.py \
  --count 400 \
  --output AI/data/experiments/schema_v2/calibration_candidates_400.csv \
  --report AI/data/experiments/schema_v2/calibration_report.json
```

## Known source-data facts

- The analysis CSV and action JSON each contain 4,409 rows.
- Action objects use the key `action`, not `mode`; the reader accepts both only as legacy metadata.
- All aligned rows have identical emotion/situation inputs, but 44 action-side worry texts are cleaned translations rather than exact copies of the analysis CSV text.
- The action-generation source prompt is not present in the repository; only the resulting JSON and an empty placeholder script remain.
- Existing finetuning adapters and configs remain v1 because no reviewed v2 training dataset exists yet.
