# 고민 데이터가 만들어지는 과정

원본 페르소나와 고민에서 출발해 합성 고민, 라벨, 학습용 데이터, 검색 인덱스를 차례로 만듭니다. 아래 경로는 데이터를 준비해 파이프라인을 실행했을 때의 디렉터리 구조입니다. 앱에 전달할 파일은 [검색 인덱스와 Android 번들](retrieved/README.md)에 정리했습니다.

```text
data/
├── source/       # 사람이 정리·검토한 기준 입력
├── generated/    # 현재 모델이 생성한 초안
├── labeled/      # 분석 라벨이 추가된 데이터
├── processed/    # 분할·중복 제거·검수 후 학습 준비 데이터
├── retrieved/    # Judge 연결, 검색 인덱스와 배포용 파생 번들
└── experiments/  # 비교·calibration 결과
```

`retrieved/worry_quote_index/`에는 Python 검색용 인덱스를 저장합니다. `export_android_index.py`가 이 인덱스를 읽어 `retrieved/android_index/`에 모바일용 번들을 만듭니다.

## 현재 기준 입력

| 파일 | 규모 | 설명 |
|---|---:|---|
| `source/worries/seed_worries.csv` | 141건 | 사람이 정리한 소규모 걱정·초기 분석 데이터 |

새 모델로 실험할 때도 `source/`의 원본은 보존하고 결과를 별도 폴더에 저장합니다.

## Gemma 4로 생성하는 파일

기본 설정은 `AI/data_pipeline/configs/gemma4.json`입니다.

```text
generated/worries/nemotron_balanced/age6_situation13_per100_s3407/
  ├─ personas.jsonl                 # 실제 생성 입력
  ├─ generated_worries.jsonl        # 생성 고민
  ├─ labeled_understanding.jsonl    # blind v2 Understanding
  ├─ all_results.jsonl              # 입력·생성·판정 통합
  ├─ statistics.json
  └─ generation_state.json

source/worries/seed_worries.csv
  └─ labeled/worries/gemma4_seed_worries_141_labeled.csv
       └─ processed/gemma4_test_v1.csv

generated/worries/persona_situation_panel/persona1000_situation13_s3407/
  ├─ personas.jsonl                # Persona × Situation 생성 배정
  ├─ generated_worries.jsonl       # 품질 Judge를 통과한 생성 원문
  ├─ quality_judgments.jsonl
  ├─ candidate_attempts.jsonl
  ├─ failed_rows.jsonl
  └─ statistics.json

labeled/worries/persona_situation_panel/persona1000_situation13_s3407/
  ├─ labeled_understanding.jsonl   # summary, Emotion, Situation 추출 결과
  ├─ all_results.jsonl             # 생성 입력·원문·추출 라벨 통합
  ├─ label_checkpoint.jsonl
  ├─ label_failures.jsonl
  ├─ splits/                       # Persona 단위 train/validation/test
  ├─ worry_generation_review.html
  └─ strict_primary/               # target과 추출 primary가 일치한 결과
```

연령 균형 실험은 6개 연령대와 13개 상황을 조합합니다. 감정은 생성한 고민을 읽고 분류합니다. 각 표본이 끝날 때마다 JSONL과 진행 상태를 저장하며, 분석 실패는 `failed_rows.jsonl`에서 확인할 수 있습니다.

`experiments/`에는 시간적 연속성 평가부터 맥락 조합, 사건 생성, 후속 고민 평가까지 각 단계의 중간 결과가 쌓입니다.

## 실행 순서

아래 명령은 저장소 루트에서 실행합니다. 1~2단계는 페르소나별 v2 고민 생성과 라벨링에, 3~5단계는 기존 v1 CSV 학습에 사용합니다.

```bash
# 캐시와 Transformers 호환성 검사 (모델 가중치는 메모리에 올리지 않음)
python AI/data_pipeline/check_models.py

# 1. 페르소나별 고민 생성 및 품질 검사
python AI/data_pipeline/worry_generation/run_pipeline.py

# 2. 생성 조건을 가린 상태에서 v2 라벨 추출
python AI/data_pipeline/label_extraction/run_worry_labeling.py

# 3. 평가용 고민 원문에 v1 라벨을 붙일 때 실행
python AI/data_pipeline/label_extraction/tools/worries.py \
  --input AI/data/source/worries/seed_worries.csv \
  --output AI/data/labeled/worries/gemma4_seed_worries_141_labeled.csv \
  --column worry

# 4. 기존 v1 학습 데이터 준비
python AI/data_pipeline/label_extraction/tools/prepare_training.py

# 5. E2B-it LoRA 학습과 평가
python AI/finetuning/train.py --config configs/base.json
python AI/finetuning/evaluate.py --config configs/base.json
```

연령 균형 생성기는 `--per-cell 1 --max-samples 1`로, 개별 고민 분석은 `--limit 1`로 표본 한 건을 점검할 수 있습니다.

## 이전 결과

Qwen 2.5·Qwen 3·Gemma 3로 진행한 실험의 생성 데이터와 학습 결과(46GB)는 개발용 보관본 `AI/archive/20260825_gemma3_qwen_legacy/payload/`에 있습니다.

## 실험 조건 기록

원본은 `raw/`와 `source/`에 보존합니다. 모델 ID와 리비전을 기록하고, 프롬프트나 라벨 스키마를 바꾸면 별도 출력에 저장합니다. 분석에 실패한 행도 따로 기록합니다.

기본 CSV 학습 경로는 v1 규격입니다. `prepare_training.py`로 라벨과 중복을 검사한 뒤 학습 파일과 평가 파일을 나눕니다. v2 교사 라벨을 사용한 E2B 실험은 [증류 보고서](../finetuning/DISTILLATION_EVALUATION.md)에서 확인할 수 있습니다.
