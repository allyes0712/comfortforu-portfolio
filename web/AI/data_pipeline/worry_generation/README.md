# Worry generation

이 디렉터리는 Persona마다 schema v2 Situation 13개를 하나씩 배정하여 Worry를
생성하고 Persona 기반 품질 Judge를 통과시키는 **생성 단계만** 담당한다.

```powershell
python -X utf8 AI/data_pipeline/worry_generation/run_pipeline.py
```

기본 출력 위치:

```text
AI/data/generated/worries/persona_situation_panel/persona1000_situation13_s3407/
```

주요 생성 산출물은 `personas.jsonl`, `generated_worries.jsonl`,
`quality_judgments.jsonl`, `candidate_attempts.jsonl`, `failed_rows.jsonl`이다.
중단된 생성은 `--resume`으로 이어서 실행한다.

Emotion/Situation 라벨 추출은 생성과 분리되어 있다. 생성이 끝난 뒤 다음 명령을
별도로 실행한다.

```powershell
python -X utf8 AI/data_pipeline/label_extraction/run_worry_labeling.py
```

라벨 결과는 `AI/data/labeled/worries/persona_situation_panel/` 아래에 저장된다.
자세한 파일 구성과 재개 방법은 `label_extraction/README.md`를 참고한다.

## 간소화 JSON 내보내기

라벨 단계의 `all_results.jsonl` 또는 `label_checkpoint.jsonl`에서 식별자, Worry,
summary와 Emotion/Situation 라벨만 JSON 배열로 내보낼 수 있다.

```powershell
python -X utf8 AI/data_pipeline/worry_generation/export_compact_json.py `
  AI/data/labeled/worries/persona_situation_panel/persona1000_situation13_s3407/all_results.jsonl `
  AI/data/labeled/worries/persona_situation_panel/persona1000_situation13_s3407/compact.json
```

Nemotron persona 수집과 과거 balanced 생성기는 `nemotron_generation/`에 있다.
# 다른 Persona 데이터셋 사용

`run_pipeline.py --input`은 CSV, JSON 배열, JSONL을 지원한다. 다른 컬럼명은
`--column-map` JSON으로 persona_id/persona_summary에 매핑한다. 인구통계 메타데이터는
선택 사항이며 `--num-personas`와 서로 다른 `--id-prefix`를 명시하면 작은 데이터셋이나
여러 데이터셋을 구분하여 생성할 수 있다. 내용이 바뀐 입력은 같은 출력 폴더에서 재개하지 않는다.
상세 실행 및 최종 검색 번들 연결은 [데이터셋 파이프라인 안내](../../retrieve_emb/DATASET_PIPELINE.md)를 참고한다.
