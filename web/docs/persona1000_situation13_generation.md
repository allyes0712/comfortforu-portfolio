# Persona 1,000 x Situation 13 일반 Worry 생성 메모

## 목적

- 서로 다른 Persona 1,000명을 고정한다.
- 각 Persona에서 schema v2 Situation 13개를 하나씩 생성한다.
- 총 목표량은 13,000건이다.
- Situation을 Persona 적합도로 선택하지 않는다. 모든 Persona에 모든 Situation을
  할당하여 라벨 쏠림을 구조적으로 막는다.
- Emotion은 생성 조건으로 주지 않고 생성 후 blind Understanding으로 측정한다.

## 품질 게이트

각 `Persona x Situation` 셀은 다음 순서로 처리한다.

```text
Worry 생성
  -> Persona 품질 Judge
  -> Worry 원문만 보는 blind Situation Judge
  -> target이 primary/secondary 중 하나면 채택
  -> 불합격이면 같은 Persona x Situation으로 재생성
```

Persona 품질 Judge는 Persona 모순, 구체적 grounding, 목표 Situation 충실도,
자연스러움, 단일 고민 집중도, unsupported fact, demographic stereotype을 검사한다.
기본 후보 생성 횟수는 셀당 최대 3회다. 3회 모두 실패한 셀은
`failed_rows.jsonl`에 남으며 자동으로 다른 라벨로 바꾸거나 삭제하지 않는다.

## 사전 확인

저장소 루트에서 실행한다.

```powershell
python -X utf8 AI/data_pipeline/check_models.py --only inference
```

Ollama에 `gemma4:26b`가 준비되어 있어야 한다. 기본 입력은 기존 balanced corpus의
7,782개 고유 Persona다.

## 1. 배정표만 만들기

모델 호출 없이 1,000명과 13,000개 셀을 먼저 확인한다.

```powershell
python -X utf8 AI/data_pipeline/worry_generation/run_pipeline.py --prepare-only
```

기본 출력 디렉터리:

```text
AI/data/generated/worries/persona_situation_panel/persona1000_situation13_s3407/
```

이미 배정표가 만들어진 뒤 다음 단계로 진행할 때는 `--resume`을 붙인다.

## 2. Smoke run

먼저 10개 셀만 실제 생성·판정한다.

```powershell
python -X utf8 AI/data_pipeline/worry_generation/run_pipeline.py `
  --resume `
  --max-samples 10
```

`candidate_attempts.jsonl`에서 `QUALITY_REJECT`, `LABEL_MISMATCH`, `ACCEPTED` 비율과
Judge 이유를 검토한다. 기준을 바꿔야 한다면 전체 실행 전에 코드와 새 출력
디렉터리를 확정한다.

## 3. 전체 실행

```powershell
python -X utf8 AI/data_pipeline/worry_generation/run_pipeline.py --resume
```

생성이 끝나면 같은 명령이 자동으로 primary 정확 일치 데이터셋을
`strict_primary/`에 내보내고 `worry_generation_review.html`을 만든다. 생성만
필요한 경우 각각 `--skip-final-filter`, `--skip-html`을 사용할 수 있다.

한 셀은 생성, Persona Judge, summary 정제, Emotion 추출, Situation 추출의 최소
5회 모델 호출을 사용한다.
재생성이 발생하면 호출 수가 늘어나므로 장시간 실행을 전제로 한다. 각 채택 행과
후보 시도는 즉시 JSONL에 append되고 상태 파일도 셀마다 갱신된다. 중단 후 같은
명령으로 이어서 실행할 수 있다.

기본 채택 기준은 target Situation이 blind label의 primary 또는 secondary에 있는
경우다. primary 일치를 강제하려면 새 출력 디렉터리에서 다음 옵션을 사용한다.

라벨 추출은 `separate_summary_emotion_situation_v1`부터 세 guide를 독립적으로
호출한다. 이전 combined Understanding 프롬프트로 시작한 출력 디렉터리에는 resume할
수 없으며 반드시 새 출력 디렉터리를 사용한다.

```powershell
python -X utf8 AI/data_pipeline/worry_generation/run_pipeline.py `
  --output-dir AI/data/generated/worries/persona_situation_panel/persona1000_primary_s3407 `
  --require-primary-match
```

## 4. 실패 셀 재시도

후보 3회 소진으로 실패한 셀을 다시 시도한다.

```powershell
python -X utf8 AI/data_pipeline/worry_generation/run_pipeline.py `
  --resume `
  --retry-failures
```

성공한 `sample_id`가 생기면 이전 failure 기록이 있어도 완료로 처리된다.

## 주요 산출물

- `selected_personas.json`: 선택된 1,000 Persona
- `personas.jsonl`: 13,000개 Persona x Situation 배정표
- `candidate_attempts.jsonl`: 채택 및 거절된 모든 후보와 이유
- `generated_worries.jsonl`: 최종 채택 Worry
- `quality_judgments.jsonl`: Persona 품질 Judge 결과
- `labeled_understanding.jsonl`: blind schema v2 Understanding
- `all_results.jsonl`: 생성, 품질, 라벨 결과 통합본
- `failed_rows.jsonl`: 후보 횟수를 소진한 셀
- `generation_state.json`: 실행 중 진행 상태
- `statistics.json`: 완료 통계

13,000개가 모두 완료되면 Persona 단위로 다음 파일을 자동 생성한다.

```text
splits/train.jsonl       # 800 Persona, 10,400건
splits/validation.jsonl  # 100 Persona, 1,300건
splits/test.jsonl        # 100 Persona, 1,300건
splits/manifest.json
```

동일 Persona의 13개 Worry는 항상 같은 split에 들어간다.

## 라벨 일치 분석

생성 target Situation과 blind Understanding에서 추출된 primary/secondary Situation을
비교한다.

```powershell
python -X utf8 AI/data_pipeline/evaluate/persona_situation_label_alignment.py
```

기본 출력은 실행 디렉터리의 `label_alignment_report.md`와
`label_alignment.json`이다. 최종 채택본은 target이 primary 또는 secondary에 포함되는
것이 채택 조건이므로, 보고서는 처음 라벨링된 후보와 모든 라벨링 시도의 일치율도
별도로 제시한다.

Primary가 target과 다르게 판정된 최종 사례를 브라우저에서 검토한다.

```powershell
python -X utf8 AI/data_pipeline/worry_generation/render_review.py
```

기본 출력은 실행 디렉터리의 `worry_generation_review.html`이다. 최종 primary 일치본,
secondary-only 제외본, 라벨 게이트 탈락 시도, 필터 전 채택본을 전환해 볼 수 있다.

## 운영상 주의

- `--prepare-only` 뒤 실제 실행에는 반드시 `--resume`을 사용한다.
- 실행 중 `all_results.jsonl`이나 `failed_rows.jsonl`을 수동 편집하지 않는다.

## Primary 일치 데이터만 내보내기

최종 채택본 중 target Situation이 추출된 primary Situation과 정확히 같은 행만
별도 데이터셋으로 정리하려면 다음을 실행한다. 원본은 변경하지 않으며,
secondary로만 회수된 행은 검토할 수 있도록 별도 파일에 남긴다.

```bash
python -X utf8 AI/data_pipeline/worry_generation/filter_primary_matches.py
```

기본 출력은 실행 디렉터리 아래 `strict_primary/`이며, `all_results.jsonl`,
구성요소별 JSONL, `excluded_secondary_only.jsonl`, Persona 단위 80/10/10 split,
필터 및 건수 정보를 담은 `manifest.json`을 생성한다.
- 실패 셀을 제거한 채 학습에 사용하면 어려운 Situation부터 줄어들 수 있다.
- 동일 모델이 생성과 Judge를 함께 담당하므로 smoke run을 사람 눈으로 검토한다.
- 최종 학습 데이터 확정 전 Situation별 acceptance rate와 Persona별 13개 완성 여부를
  다시 확인한다.
