# 데이터셋 교체 및 추가 실행

새 데이터는 새 버전 출력 폴더에서 실행합니다. `--resume`은 같은 데이터/설정으로
중단한 실행을 재개할 때 사용합니다. 입력 행 추가, 삭제, 텍스트 수정은 새 실행입니다.
현재 승인 연결은 그대로 보존하며 새 버전은 별도로 검토한 뒤 사용 경로를 전환합니다.

## 전체 데이터 파이프라인

```mermaid
flowchart TD
    persona["페르소나 × 13개 상황"] --> generate["고민 초안 생성 및 품질 판정"]
    generate -->|통과| worry["고민 요약과 감정·상황 라벨 추출"]
    external["외부 고민 원문"] --> worry
    quote["명언 원문과 고유 ID"] --> label["명언의 적용 상황과 라벨 추출"]
    worry --> split["페르소나 단위로 학습·검증·테스트 세트 분할"]
    worry --> candidates["요약과 적용 상황의 유사도에 라벨 점수를 더해 고민당 최대 50개 명언 검색"]
    label --> candidates
    candidates --> judge["평가 모델이 고민–명언 쌍의 적합성 판정"]
    judge -->|승인| links["고민별로 승인된 명언 ID 저장"]
    links -->|전체 판정 완료| index["고민 원문·명언 적용 상황을 임베딩해 Python 검색 인덱스 구축"]
    index --> bundle["Android 번들로 변환 · JSONL 레코드, Float32 벡터, 매니페스트"]
    bundle --> review["번들 검토 후 앱 검색 자산에 반영"]
```

오프라인에서는 **고민 하나에 어울리는 명언 최대 50개**를 찾아 적합성을 판정합니다. 앱에서는 반대로 **사용자 입력과 비슷한 고민 최대 50개**를 먼저 찾고, 그 고민들에 이미 승인된 명언을 추천 후보로 모읍니다. [후보 판정과 번들 생성 코드](run_dataset_pipeline.py) · [앱의 추천 흐름](../../README.md#앱에서-위로-문구를-고르는-과정)

## 1. 다른 Persona 데이터로 Worry 생성

Persona 파일은 UTF-8 CSV, JSON 배열, JSONL을 지원합니다.
필수 값은 고유한 `persona_id`와 비어 있지 않은 `persona_summary`입니다.
age_band, occupation, family_type, sex는 있으면 균형 선택에 사용하며 없으면 빈 값으로
처리합니다. 하나의 Persona는 한 행이어야 합니다. 동일 Persona의 여러 기존 Situation
행을 그대로 넣으면 중복 ID 오류가 납니다. 원본 Persona 목록을 넣으세요.

컬럼명이 다르면 다음 매핑 파일을 만듭니다.

```json
{"persona_id":"external_id","persona_summary":"description"}
```

```powershell
python -X utf8 AI/data_pipeline/worry_generation/run_pipeline.py `
  --input path/to/personas.csv --column-map path/to/columns.json `
  --num-personas 200 --id-prefix datasetB- `
  --output-dir AI/data/generated/worries/datasetB_v1 --prepare-only
```

`--num-personas`는 실제 행 수 이하여야 합니다. 1,000개가 기본값이므로 작은 데이터셋에서는
명시하세요. 전체 13개 Situation별로 생성하므로 200개 Persona면 2,600개 배정입니다.
1,000개 초과 시 기존 제한대로 `--allow-more-than-1000-personas`를 사용합니다.
`--id-prefix`는 ASCII 영문/숫자/하이픈/밑줄로 지정합니다. 여러 생성 결과를 나중에 합칠 때
서로 다른 prefix를 써서 `p0001-s01` 같은 ID 충돌을 방지하세요. Persona ID 자체도 여러
데이터셋에서 같은 사람을 일관되게 식별해야 학습 분할 시 누수를 막을 수 있습니다.

위 명령에서 `--prepare-only`를 빼고 `--resume`을 붙여 실제 생성합니다.
소량 점검은 `--max-samples 1`을 추가합니다. 전체 생성 전에 실제 Persona 배정을 확인하세요.
같은 파일 경로라도 내용이나 컬럼 매핑 결과가 달라지면 재개를 거부합니다.
이전 버전의 fingerprint 없는 생성 실행은 새 출력 폴더로 시작해야 합니다.

## 2. 생성 결과 라벨링

```powershell
python -X utf8 AI/data_pipeline/label_extraction/run_worry_labeling.py `
  --generation-dir AI/data/generated/worries/datasetB_v1 `
  --output-dir AI/data/labeled/worries/datasetB_v1
```

생성과 라벨링은 분리되어 있습니다. 입력 파일은 generated 폴더의 run_config.json,
personas.jsonl, generated_worries.jsonl, quality_judgments.jsonl입니다.
결과 `all_results.jsonl`을 검색 파이프라인에 넣습니다. train/test는 Persona 단위로 분할합니다.
동일 생성 run에서 후속 생성 행만 추가됐다면 라벨링 `--resume`이 가능합니다.
기존 행의 내용/Persona/품질 결과가 바뀌면 새 출력 폴더가 필요합니다.
source_snapshot.json이 없는 이전 라벨링 실행도 새 폴더로 실행하세요.

외부 Worry/Quote 원문에는 먼저 독립 라벨 추출기를 적용해야 합니다.
Worry: `AI/data_pipeline/label_extraction/tools/worries.py --help`.
Quote: 해당 label_extraction README의 Quote 추출 명령을 사용합니다.
새 검색 진입점은 raw 텍스트로부터 자동 라벨 생성까지 대신하지 않습니다.

## 3. 여러 Worry/Quote 파일에서 최종 번들 생성

입력은 CSV, JSON 배열, JSONL입니다. 배열형 라벨을 CSV에 넣을 때는 JSON 문자열로 저장합니다.

| 종류 | 필수 필드 |
|---|---|
| Worry | sample_id, worry, summary 또는 case (understanding.summary도 허용) |
| Quote | quote_id, quote, case 또는 summary |

Quote ID는 숫자 및 문자열 모두 가능하고, Worry ID는 체크포인트 파일명으로 사용하므로
ASCII 영문/숫자/하이픈/밑줄이어야 합니다. 각 종류 내 ID 중복은 오류입니다.
앱 배포용 slim JSONL의 `id` 필드는 여기 입력 스키마와 다릅니다. labeled 원본을 사용하세요.
없는 라벨은 가산점 0이며, 없는 summary/case는 라벨 추출 안내와 함께 실패합니다.

```powershell
python -X utf8 AI/retrieve_emb/run_dataset_pipeline.py `
  --worries path/to/old_worries.jsonl --worries path/to/new_worries.jsonl `
  --quotes path/to/old_quotes.jsonl --quotes path/to/new_quotes.jsonl `
  --output-dir AI/data/retrieved/dataset_runs/datasetB_v1 `
  --model-artifact C:/Users/c/Documents/GitHub/comfortforu_kotlin/app/src/main/assets/models/embeddinggemma-300m-Q4_0.gguf `
  --prepare-only
```

실제 실행은 동일 명령에서 `--prepare-only`를 빼고 `--resume`을 추가합니다.
파일 하나만 사용할 때는 `--worries`, `--quotes`를 각 한 번만 줍니다.
Quote가 50개보다 적으면 후보 수는 실제 Quote 개수까지 자동 축소합니다.
직접 run_worry_quote_full.py를 실행할 때는 올바른 `--top-k`를 지정해야 합니다.

```text
datasetB_v1/
  dataset_contract.json       # 입력 파일 hash와 실행 설정
  inputs/                    # 정규화해 합친 입력
  candidate_embeddings/      # 없으면 자동 생성하는 후보 임베딩 캐시
  judge/                     # 진행, 체크포인트, 승인 연결
  python_index/              # 최종 corpus, ID 매핑, .npy
  android_bundle/            # 앱 전달 파일
  result.json                # 전체 완료 여부 및 결과 규모
```

실행 모델 기본값:

- 후보 summary/case 임베딩: `qwen3-embedding:8b` (`--candidate-model`로 변경 가능).
- 최종 원문/case 임베딩: `embeddinggemma-android-q4:latest` (`--embedding-model`).
- Judge: `--config`의 analysis 모델. 기본 gemma4 설정.
- 모델은 Ollama에 미리 준비되어 있어야 합니다. prepare-only는 모델을 호출하지 않습니다.

`--max-pairs 2`는 두 쌍만 판정한 뒤 중단합니다. 전체 Judge가 끝나기 전에는 최종 인덱스나
모바일 번들을 발행하지 않습니다. 승인된 Worry가 0개라면 빈 인덱스 대신 명확한 오류를 냅니다.
새 번들이 만들어져도 CURRENT.json이나 앱 assets를 자동 교체하지 않습니다.

## 재개와 증분의 차이

이 진입점은 새 파일 집합으로 전체 후보/Judge 과정을 재실행할 수 있게 합니다.
변경된 데이터에서 과거 쌍을 자동으로 재사용하는 증분 Judge나 Quote-Quote 연결 상속은
이번 구현에 포함되지 않습니다. 비용은 Worry 수 × min(top-k, Quote 수)에 비례합니다.
새 Quote를 추가했다면 새 버전 폴더에서 소량 검사 후 전체 실행하세요.

## 검증

```powershell
python -X utf8 -m pytest AI/retrieve/tests AI/retrieve_emb/tests AI/data_pipeline/tests/test_alternate_persona_dataset.py AI/data_pipeline/tests/test_persona_situation_panel.py AI/data_pipeline/tests/test_worry_labeling.py -q
```

통합 테스트는 모델 호출만 대체하고 실제 생성 배정, 저장, 라벨 결과 병합, Judge 체크포인트,
재개, 인덱스 빌드, f32 export를 실행합니다. 따라서 경로/스키마/데이터 손상 방지는 검증하지만
모델의 모든 새 도메인에 대한 품질을 보장하지는 않습니다.
실제 모델용 최소 예시는 `AI/retrieve_emb/examples/portability/`에 있습니다.

### 2026-09-30 검증 결과

- 관련 자동 테스트 66개 통과. CSV/JSON/JSONL Persona 교체, 추가 Worry/Quote 파일,
  문자열 ID, 중단/재개, 변경된 입력 거부, 캐시 생성과 모바일 export를 포함합니다.
- 실제 로컬 모델로 Persona 2개 중 1개 Situation만 생성해 비용을 제한했습니다.
  Worry 생성과 라벨 추출, 새 Quote와의 Judge 1쌍 승인, 768차원 Q4 임베딩,
  Android 번들 생성까지 완료했습니다.
- 결과: `AI/data/experiments/dataset_portability_v1/retrieval/result.json`.
  생성 단계의 나머지 25개 배정은 의도적으로 실행하지 않았습니다.
- Android 기기의 실제 검색 수치 일치는 별도 검증이 필요합니다.
