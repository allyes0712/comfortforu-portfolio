# Label extraction

이 디렉터리는 입력 종류에 따라 추출기를 분리한다.

- `worry_extractor.py`: 실제 사용자의 Worry에서 summary, Emotion, Situation을 추출
- `quote_extractor.py`: Quote가 필요한 가상 독자의 선행 상태를 추론
- `worry_prompts.py`: Worry 전용 프롬프트
- `quote_prompts.py`: legacy Quote 프롬프트를 실행 가능한 형태로 정리한 모듈

## 생성 Worry 일괄 라벨링

Persona-Situation 생성 단계가 끝난 뒤 다음 명령을 별도로 실행한다.

```powershell
python -X utf8 AI/data_pipeline/label_extraction/run_worry_labeling.py
```

기본 입력은
`AI/data/generated/worries/persona_situation_panel/persona1000_situation13_s3407`,
기본 출력은
`AI/data/labeled/worries/persona_situation_panel/persona1000_situation13_s3407`이다.
입력과 출력은 각각 `--generation-dir`, `--output-dir`로 바꿀 수 있다.

라벨 폴더에는 `labeled_understanding.jsonl`, `all_results.jsonl`,
`label_checkpoint.jsonl`, `label_failures.jsonl`, `statistics.json`, Persona 단위
`splits/`, `strict_primary/`, `worry_generation_review.html`이 생성된다. 생성 원문과
품질 Judge 결과는 생성 폴더에 그대로 유지한다. 중단된 라벨링은 다음처럼 재개한다.

```powershell
python -X utf8 AI/data_pipeline/label_extraction/run_worry_labeling.py --resume
```

Worry는 관찰된 원문을 분류하지만, Quote에는 사용자의 상황이 직접 들어 있지 않다.
따라서 Quote 결과는 사실 추출이 아니라 **Quote를 만나기 전 가상 독자의 상태 추론**이다.

생성된 Worry 원문만 입력받아 schema v2 Understanding을 추출하는 코드다.

```python
from label_extraction import extract_worry_labels

understanding, validation = extract_worry_labels(
    label_model,
    worry,
    seed=3407,
    max_retries=3,
)
```

출력에는 `summary`, Emotion `primary`/`secondary`, Situation
`primary`/`secondary`가 포함된다. 세 항목은 각각 전용 guide로 독립 호출한 뒤 하나의
Understanding으로 합친다. summary는 legacy case의 목적대로 원문을 단순 축약하지 않고,
불필요한 고유명사·수치·시험명·기관명·구체 행동을 일반화한 1~2문장 정제 요약이다.
실패 발생 여부, 관계 유형, 핵심 감정처럼 라벨 판정에 필요한 정보는 유지한다.
Emotion guide에는 기존 16개 정의가 포함된다.
모델 호출은 temperature 0으로 수행하며, 각 단계의 JSON 파싱 또는 스키마 검증 실패
시 해당 단계만 오류를 프롬프트에 붙여 재시도한다.

현재 프롬프트 버전은 `separate_summary_emotion_situation_v2`이다. 생성 run의
`run_config.json`과 각 라벨 결과에 이 버전을 기록하므로, 이전 combined 프롬프트로
시작한 run에는 새 결과를 이어 붙일 수 없다.

라벨 목록, Situation 정의와 JSON 검증 규칙은 파인튜닝에서도 사용하는 공용 계약인
`AI/finetuning/src/worry_model/schema_v2.py`에 있다. 실제 Understanding 및
Intervention 프롬프트는 이 디렉터리의 `worry_prompts.py`에 있다. 기존
`AI/finetuning/src/worry_model/prompts_v2.py`는 호환 import만 제공한다.

일괄 라벨링, schema migration, 학습 CSV 준비 같은 CLI는 `tools/`에 있다.

```powershell
python -X utf8 AI/data_pipeline/label_extraction/tools/worries.py --help
python -X utf8 AI/data_pipeline/label_extraction/tools/prepare_training.py
```

## Legacy Quote 처리

현재 Quote 가이드 버전은 `legacy_quote_dual_flow_v3`다. 문구가 뒷받침하는 최소한의
선행 상태만 추론하고, Situation/Behavior/Solution의 판단 순서와 경계 예시를 제공한다.
Case에는 시험명·수치·고유명사와 근거 없는 사건을 추가하지 않도록 명시한다.
일반 case와 임베딩용 case는 동일한 기본 가이드를 공유하며, Worry summary처럼
60~120자, 중립적인 1~2문장으로 사건·상태와 핵심 감정을 서술한다.
임베딩용 case의 기존 2~3문장 및 미충족 욕구 서술 지시는 제거했다.
Behavior/Solution은 참고 입력으로만 유지하며, 필요한 지원을 설명하는 문장을 추가하지 않는다.
Emotion 가이드는 참고용이며 실제 추출 단계에는 포함되지 않는다.
기존 계약상 Situation은 정확히 2개, Behavior/Solution은 각각 1개다. 정보가 적은
Quote의 강제 선택 한계는 남아 있으며, 모델은 약한 추론을 reason에 표시하도록 안내한다.
이 규칙은 프롬프트 지침이며 의미적 정확성을 코드가 보장하는 것은 아니다.

legacy notebook에는 서로 다른 두 Quote 경로가 있었다.

```python
from label_extraction import (
    extract_quote_case_situation,
    extract_quote_embedding_profile,
)

# 최종 Quote 라벨링 체인에서 실제 사용했던 경로
labels, validation = extract_quote_case_situation(
    label_model,
    quote,
    seed=3407,
)
# labels: {"case": "...", "situation": ["...", "..."]}

# Worry 임베딩 검색을 위해 별도로 사용했던 경로
profile, validation = extract_quote_embedding_profile(
    label_model,
    quote,
    seed=3407,
)
# profile: {"behavior": "...", "solution": "...", "case": "..."}
```

첫 번째 경로는 `case + Situation 2개`만 생성한다. legacy notebook에 Emotion,
behavior, solution 프롬프트도 있었지만 최종 라벨링 체인에서는 비활성화되어 있었다.
두 번째 경로는 `behavior -> solution -> target user case` 순서로 실행되며, 마지막
case를 실제 Worry와 임베딩 매칭하기 위한 표현으로 사용했다.

## Quote 전체 실행과 재개

```powershell
python -X utf8 AI/data_pipeline/label_extraction/tools/batch_quotes.py `
  --legacy-git --output-dir AI/data/labeled/quotes/legacy_quote_dual_flow_v3_all
```

`--legacy-git`은 Git HEAD의 기존 Quote 262개와 quote_id를 읽어 입력 스냅샷을 저장한다.
기존 라벨은 재사용하지 않는다. 직접 준비한 JSON 배열은 `--input path/to/quotes.json`으로
지정한다. 각 행에는 `quote_id`, `quote`가 필요하다. 두 경로를 실행하므로 기본 5회 호출/Quote다.
Emotion은 추출하지 않는다.

기존 실행을 이어갈 때 같은 명령에 `--resume`을 붙인다. 성공한 경로를 재사용하고 실패한
경로만 다시 실행한다. 모델·프롬프트·추출 코드·입력 스냅샷이 달라지면 재개를 거절한다.
출력 폴더에는 원문과 출처의 `input.json`, 실행 계약 `run_config.json`, 경로별 체크포인트,
진행 상태 `progress.json`, 성공 결과 `labeled_quotes.jsonl`, 실패 기록 `failures.jsonl`을 저장한다.
최종 결과의 `case`는 임베딩용, `label_case`는 일반 case이며 두 값을 모두 보존한다.

검토 HTML과 통계를 생성하는 명령:

```powershell
python -X utf8 AI/data_pipeline/label_extraction/tools/render_quote_review.py `
  AI/data/labeled/quotes/legacy_quote_dual_flow_v3_all
```
