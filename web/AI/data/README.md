# Data layout and lineage

최종 검색/Android 전달 산출물은 [retrieved/README.md](retrieved/README.md)에서 확인합니다.
현재 기준은 `embeddinggemma_android_q4_v1`이며 이전 BF16 결과는 retrieved/archive에 보관합니다.

모델을 바꿔도 원본과 산출물이 섞이지 않도록 데이터 계보 단계로 분리합니다.

```text
data/
├── source/       # 사람이 정리·검토한 기준 입력
├── generated/    # 현재 모델이 생성한 초안
├── labeled/      # 분석 라벨이 추가된 데이터
├── processed/    # 분할·중복 제거·검수 후 학습 준비 데이터
├── retrieved/    # Judge 연결, 검색 인덱스와 배포용 파생 번들
└── experiments/  # 비교·calibration 결과
```

`retrieved/worry_quote_index/`는 Python 검색용 원본 인덱스이고,
`retrieved/android_index/`는 여기서 재생성할 수 있는 모바일 전달용 파생물이다.
Android 번들은 직접 수정하지 않고 `AI/retrieve_emb/export_android_index.py`로 만든다.

## 현재 기준 입력

| 파일 | 규모 | 설명 |
|---|---:|---|
| `source/worries/seed_worries.csv` | 141건 | 사람이 정리한 소규모 걱정·초기 분석 데이터 |

`source/`는 새 모델 실행에서도 덮어쓰지 않습니다. 현재 worry 파이프라인과 무관한
quote 원문·가공 데이터는 legacy archive로 이동된 뒤 이 디렉터리에서는 제거했습니다.

## 현재 기본 Gemma 4 산출물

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

연령대 6개 × Situation 13개를 균형 제어하며 Emotion은 생성 조건으로 사용하지
않습니다. 각 sample 직후 JSONL과 상태를 저장하고 분석 실패는 `failed_rows.jsonl`에
보존합니다.

`experiments/`에는 현재 `dual_axis → composition/context → trigger → future-event v4`
재실행에 필요한 결과만 유지합니다. `nemotron_temporal_grouping_pilot_10*` 구버전은
`nemotron_dual_axis_pilot_10`으로 대체되어 삭제했습니다.

## 실행 순서

저장소 루트에서 실행합니다.

```bash
# 캐시와 Transformers 호환성만 검사; 모델 weight는 로드하지 않음
python AI/data_pipeline/check_models.py

# 1. Persona × Situation Worry 생성과 Persona 품질 검증
python AI/data_pipeline/worry_generation/run_pipeline.py

# 2. 생성 결과의 blind v2 라벨 추출과 최종 필터링
python AI/data_pipeline/label_extraction/run_worry_labeling.py

# 3. 평가용 source 걱정을 별도로 v1 분석할 때만 실행
python AI/data_pipeline/label_extraction/tools/worries.py \
  --input AI/data/source/worries/seed_worries.csv \
  --output AI/data/labeled/worries/gemma4_seed_worries_141_labeled.csv \
  --column worry

# 4. 기존 v1 학습 corpus를 다시 준비할 때만 실행
python AI/data_pipeline/label_extraction/tools/prepare_training.py

# 5. E2B-it LoRA 학습과 평가
python AI/finetuning/train.py --config configs/base.json
python AI/finetuning/evaluate.py --config configs/base.json
```

소량 생성 점검은 `--per-cell 1 --max-samples 1`, 별도 분석 점검은 `--limit 1`을
사용할 수 있습니다.

## 이전 결과

Qwen 2.5/Qwen 3 + Gemma 3로 만든 기존 생성·라벨·학습·평가 결과 46GB는
`AI/archive/20260825_gemma3_qwen_legacy/payload/`에 원래 상대 경로 그대로
보존했습니다. 기준점과 복구 목록은 해당 폴더의 `MANIFEST.md`를 참고합니다.

## 운영 규칙

- `raw/`와 `source/`를 자동 처리 코드로 수정하지 않습니다.
- 모델 ID뿐 아니라 revision도 고정합니다.
- 프롬프트나 라벨 스키마가 바뀌면 기존 결과를 덮어쓰지 않고 새 파일명을 사용합니다.
- 분석 실패 행을 조용히 삭제하지 않고 별도 파일에 기록합니다.
- labeled 결과를 바로 학습하지 않고 `prepare_training.py`로 검증·승격합니다.
- train/test는 파일 경로로 명시적으로 분리합니다.
- 스키마 v2 검수 전까지 기본 일괄 학습 출력은 v1을 유지합니다.
