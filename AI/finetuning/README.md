# Gemma 4 E2B-it 고민 분석 모델 학습·평가

감정, 상황, 솔루션, 행동을 분류하고 고민을 요약하도록 `google/gemma-4-E2B-it`을 LoRA로 학습·평가하는 코드입니다. 모델 ID와 revision, LoRA 범위는 JSON 설정에 있습니다.

이전 Gemma 3 checkpoint, adapter, ablation, 평가 결과는 `AI/archive/20260825_gemma3_qwen_legacy/`로 이동했습니다. 새 실험은 이 문서의 CLI만 사용합니다.

## 구조

```text
AI/finetuning/
├── configs/
│   ├── base.json          # Gemma 4 E2B-it 단일 기본 실험
│   └── ablation.json      # E2B-it LoRA 설정 비교
├── src/worry_model/
│   ├── config.py          # 설정 및 경로 처리
│   ├── data.py            # CSV 검증·정규화
│   ├── prompting.py       # 모델별 chat template 적용
│   ├── modeling.py        # AutoModel + PEFT 로딩
│   ├── schema.py          # 기존 v1 라벨 규격과 응답 파서
│   ├── schema_v1.py       # 명시적 v1 호환 import
│   ├── schema_v2.py       # understanding/intervention v2 schema와 validator
│   ├── prompts_v2.py      # 분리된 v2 prompt
│   ├── migration_v2.py    # 보수적인 v1 → v2 migration 규칙
│   ├── metrics_v2.py      # 검수된 v2 데이터용 분리 평가 지표
│   ├── pipeline.py        # v1/v2 prompt·parser 선택 계층
│   └── metrics.py         # 공통 평가 지표
├── train.py
├── evaluate.py
└── tests/
```

## 설치

Gemma 4 checkpoint가 요구하는 `transformers>=5.5.0` 환경에서 실행합니다.

```bash
cd AI/finetuning
python -m pip install -r requirements.txt
```

4-bit QLoRA를 사용할 때만 추가로 설치합니다.

```bash
python -m pip install bitsandbytes
```

## 학습

```bash
python train.py --config configs/base.json
```

완성된 adapter가 이미 있으면 해당 실험은 건너뜁니다. 다시 학습하려면 `--force`를 사용합니다.

```bash
python train.py --config configs/base.json --force
```

ablation 설정에서 특정 실험만 실행할 수도 있습니다.

```bash
python train.py \
  --config configs/ablation.json \
  --experiment r16_all \
  --experiment r64_attention
```

## 모델만 교체하기

같은 Gemma 4 멀티모달 계열은 코드를 수정하지 않고 `--model`로 Hugging Face 모델 ID나 로컬 경로를 전달할 수 있습니다.

```bash
python train.py \
  --config configs/base.json \
  --model google/gemma-4-E4B-it
```

또는 설정의 다음 값만 변경합니다.

```json
{
  "model": {
    "name_or_path": "google/gemma-4-E4B-it",
    "auto_model_class": "multimodal_lm"
  }
}
```

Gemma 4가 아닌 일반 text-only Causal LM으로 바꿀 때는 `auto_model_class`를 `causal_lm`으로 함께 변경해야 합니다. 프롬프트 문법은 tokenizer의 `chat_template`를 사용하고, 없으면 단순 `User/Assistant` 형식을 적용합니다.

Qwen3처럼 chat template 옵션이 있는 모델은 설정으로 전달할 수 있습니다.

```json
{
  "model": {
    "chat_template_kwargs": {"enable_thinking": false}
  }
}
```

tokenizer별 추가 옵션은 `model.tokenizer_kwargs`에 지정합니다.

Gemma 4 E2B에는 language model 외에 vision/audio tower가 있습니다. 기본 LoRA 정규식은 `model.language_model.layers.*` 아래 attention과 MLP만 선택하여 다른 modality tower를 학습 대상에서 제외합니다.

```json
{
  "name": "attention_only",
  "r": 32,
  "lora_alpha": 32,
  "target_modules": ".*language_model\\.layers\\.[0-9]+\\.self_attn\\.(q_proj|k_proj|v_proj|o_proj)"
}
```

다른 아키텍처로 교체할 때는 해당 모델의 module 이름에 맞춰 이 정규식도 변경해야 합니다. 멀티모달 모델에서 무조건 `all-linear`를 사용하면 vision/audio tower까지 LoRA가 붙을 수 있습니다.

## 평가

설정의 `output.adapter_root`에 있는 모든 adapter를 평가합니다.

```bash
python evaluate.py --config configs/base.json
```

특정 adapter만 평가할 수도 있습니다.

```bash
python evaluate.py \
  --config configs/base.json \
  --adapter adapters/baseline_r16_all_linear
```

결과는 `output.evaluation_root` 아래에 저장됩니다.

```text
evaluation_results/
├── summary.csv
└── baseline_r16_all_linear/
    ├── metrics.json
    └── predictions.csv
```

`evaluation.embedding_model`을 `null`로 설정하면 문장 임베딩 모델을 로드하지 않고 라벨 지표만 계산합니다.

## 데이터 규격

기본 학습 파일은 `AI/data/processed/gemma4_train_v1.csv`, 평가 파일은 `gemma4_test_v1.csv`입니다. 두 파일은 `AI/data_pipeline/label_extraction/tools/prepare_training.py`가 labeled 데이터의 유효성, 정확 중복, train/test overlap을 검사한 뒤 생성합니다. 두 CSV에는 다음 컬럼이 필요합니다.

| 컬럼 | 형식 | 예시 |
|---|---|---|
| `worry` | 문자열 | `아무것도 하기 싫다.` |
| `case` | 문자열 | `소진되어 휴식이 필요한 상태다.` |
| `emotion` | JSON 배열 | `["무기력"]` |
| `situation` | JSON 배열 | `["슬럼프/번아웃"]` |
| `solution` | 문자열 | `Psychological Relief` |
| `behavior` | 문자열 | `STOP` |

기존 CSV의 solution은 `"Psychological Relief"`처럼 문자열 내부에 따옴표가 한 번 더 포함되어 있습니다. 새 로더는 이를 자동으로 `Psychological Relief`로 정규화하므로 원본 CSV를 수정하지 않아도 됩니다.

잘못된 라벨이나 누락 컬럼은 학습 전에 행 번호와 함께 오류로 보고합니다.

## 주요 설정

- `model.name_or_path`: Hugging Face 모델 ID 또는 로컬 모델 경로
- `model.load_in_4bit`: QLoRA 사용 여부
- `data.max_length`: prompt와 응답을 합친 최대 token 길이
- `data.max_train_samples`: smoke test 등에서 사용할 최대 학습 행 수. 생략하면 전체 사용
- `data.max_eval_samples`: smoke test 등에서 사용할 최대 평가 행 수. 생략하면 전체 사용
- `training.max_steps`: 학습 step 수. `-1`이면 `num_train_epochs` 사용
- `experiments`: 순차 실행할 LoRA 구성
- `generation`: 평가 생성 옵션
- `evaluation.embedding_model`: case 유사도 측정 모델 또는 `null`
- `output.*`: checkpoint, adapter, 평가 결과 경로

설정 내부 상대 경로는 현재 셸 위치가 아닌 해당 JSON 파일을 기준으로 해석됩니다.

## 테스트

GPU나 모델 다운로드 없이 데이터 정규화, 응답 파싱, prompt masking을 검사할 수 있습니다.

```bash
python -m unittest discover -s tests -v
```

## 이전 노트북과 달라진 점

- Gemma 전용 `<start_of_turn>` 문자열 제거
- Unsloth 전용 학습 호출 제거
- 모델 ID와 실험 조건을 JSON 설정으로 이동
- assistant 응답 token에만 loss 적용
- prompt를 포함한 전체 출력 대신 새로 생성된 token만 디코딩
- 중복 따옴표가 포함된 solution 라벨 정규화
- 학습과 평가가 동일한 prompt/schema/parser 사용

현재 학습 config와 기존 adapter는 검수된 v2 학습 데이터가 아직 없으므로 v1을 유지합니다. v2 단건 생성·검증과 migration/calibration 절차는 [schema v2 문서](../experiments/schema_v2.md)를 참고하세요.
- adapter에 실제 사용 설정과 학습 metric 저장

과거 코드는 `archive/`에서만 참고하고 재현 가능한 새 학습·평가는 CLI에서 실행합니다.

## CPU smoke test

GPU 없이 코드 경로만 확인할 때는 작은 모델과 [configs/smoke.json](configs/smoke.json)을 사용합니다.

```bash
python train.py --config configs/smoke.json --force
```

이 설정은 8개 샘플로 1 step만 학습하고 평가 시 2개 샘플만 사용합니다. 품질 평가나 실제 모델 학습용 설정이 아닙니다.

Gemma 4 E2B-it과 GPU 경로를 2개 샘플·1 step으로 확인할 때는 다음 설정을 사용합니다.

```bash
python train.py --config configs/smoke_gemma.json --force
python evaluate.py --config configs/smoke_gemma.json
```
