# 고민과 명언에 라벨 붙이기

고민에서는 글쓴이가 겪은 사건과 감정을 읽습니다. 명언에서는 그 말이 도움이 될 만한 독자의 상황을 추론합니다. 입력에서 알 수 있는 정보가 다르므로 두 작업에 서로 다른 프롬프트와 추출기를 사용합니다. [고민 추출기](worry_extractor.py) · [명언 추출기](quote_extractor.py)

## 생성한 고민에 라벨 붙이기

페르소나별 고민 생성이 끝나면 저장소 루트에서 실행합니다.

```powershell
python -X utf8 AI/data_pipeline/label_extraction/run_worry_labeling.py
```

기본 입력은
`AI/data/generated/worries/persona_situation_panel/persona1000_situation13_s3407`,
기본 출력은
`AI/data/labeled/worries/persona_situation_panel/persona1000_situation13_s3407`입니다.
입력과 출력은 각각 `--generation-dir`, `--output-dir`로 바꿀 수 있습니다.

결과 폴더에는 `labeled_understanding.jsonl`, 전체 결과, 체크포인트, 실패 기록, 통계, 검토용 HTML이 저장됩니다. `splits/`에는 페르소나별 분할을, `strict_primary/`에는 주 상황이 일치한 결과를 모읍니다. 중단된 라벨링은 같은 설정에서 이어서 실행합니다.

```powershell
python -X utf8 AI/data_pipeline/label_extraction/run_worry_labeling.py --resume
```

## 고민 한 건의 분석 과정

추출기는 고민 원문을 받아 v2 스키마에 맞는 요약과 감정·상황 라벨을 반환합니다.

```python
from label_extraction import extract_worry_labels

understanding, validation = extract_worry_labels(
    label_model,
    worry,
    seed=3407,
    max_retries=3,
)
```

요약, 감정, 상황을 각각 한 번씩 요청하고 결과를 합칩니다. `summary`는 시험명, 고유명사, 수치 같은 세부사항을 일반화한 1~2문장입니다. 사건이 이미 일어났는지, 누구와의 관계가 문제인지, 글쓴이가 어떤 감정을 표현했는지는 보존합니다. 감정은 16개 정의에서 고릅니다. 감정과 상황 모두 `primary`와 `secondary`를 기록합니다.

모델 온도는 0입니다. JSON 파싱이나 라벨 검증에 실패하면 해당 단계의 오류를 프롬프트에 덧붙여 그 단계만 재시도합니다. `run_config.json`과 결과마다 프롬프트 버전(`separate_summary_emotion_situation_v2`)을 기록하므로 버전이 다른 실행은 따로 시작합니다.

허용하는 라벨과 JSON 규칙은 파인튜닝 코드와 공유합니다. 일괄 라벨링, 스키마 변환, 학습 CSV 준비 도구는 `tools/`에 있습니다. [라벨 스키마](../../finetuning/src/worry_model/schema_v2.py) · [고민 프롬프트](worry_prompts.py)

```powershell
python -X utf8 AI/data_pipeline/label_extraction/tools/worries.py --help
python -X utf8 AI/data_pipeline/label_extraction/tools/prepare_training.py
```

## 명언이 쓰일 상황 추론하기

명언 프롬프트(`legacy_quote_dual_flow_v3`)는 문구가 뒷받침하는 범위에서 독자가 어떤 상황에 있었을지 추론합니다. 일반 분석과 임베딩용 분석 모두 시험명, 수치, 고유명사 등 근거 없는 세부사항을 덧붙이지 않고, 사건과 감정을 중립적인 1~2문장(60~120자)으로 씁니다. 행동과 해결책 라벨은 상황을 기술할 때 참고하며 감정은 따로 추출하지 않습니다.

기존 데이터 규격은 상황 2개, 행동과 해결책을 각각 1개 요구합니다. 짧은 명언만으로 이를 결정하기 어려운 경우에는 근거가 약하다는 점을 `reason`에 기록하도록 했습니다. [명언 프롬프트](quote_prompts.py)

명언을 처리하는 두 경로는 다음과 같습니다.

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

첫 번째 경로에서는 명언을 건넬 만한 상황 설명과 상황 라벨 2개를 만듭니다. 두 번째 경로에서는 행동과 해결책을 차례로 추론하고, 그 정보를 바탕으로 고민과 임베딩을 비교할 때 사용할 상황 설명을 작성합니다.

## 전체 명언에 라벨 붙이기

```powershell
python -X utf8 AI/data_pipeline/label_extraction/tools/batch_quotes.py `
  --input path/to/quotes.json --output-dir AI/data/labeled/quotes/legacy_quote_dual_flow_v3_all
```

`--legacy-git`은 원본 프로젝트의 Git 이력에서 명언 262개와 ID를 읽습니다. 포트폴리오에서 실행할 때는 `quote_id`, `quote`를 갖춘 JSON 배열을 준비해 `--input path/to/quotes.json`으로 전달합니다. 기본적으로 두 경로를 합쳐 명언당 모델을 다섯 번 호출합니다.

기존 실행을 이어갈 때 같은 명령에 `--resume`을 붙입니다. 성공한 경로를 재사용하고 실패한
경로만 다시 실행합니다. 모델·프롬프트·추출 코드·입력 스냅샷이 달라지면 재개를 거절합니다.
출력 폴더에는 원문과 출처의 `input.json`, 실행 계약 `run_config.json`, 경로별 체크포인트,
진행 상태 `progress.json`, 성공 결과 `labeled_quotes.jsonl`, 실패 기록 `failures.jsonl`을 저장합니다.
최종 결과의 `case`는 임베딩용, `label_case`는 일반 case이며 두 값을 모두 보존합니다.

아래 명령으로 검토용 HTML과 통계를 만듭니다.

```powershell
python -X utf8 AI/data_pipeline/label_extraction/tools/render_quote_review.py `
  AI/data/labeled/quotes/legacy_quote_dual_flow_v3_all
```
