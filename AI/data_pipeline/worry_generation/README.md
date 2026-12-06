# 페르소나별 고민 생성

페르소나 한 명에게 상황 13개를 하나씩 배정해 고민을 생성합니다. 평가 모델은 각 고민이 그 인물의 생활 배경과 주어진 상황에 맞는지 확인합니다.

```powershell
python -X utf8 AI/data_pipeline/worry_generation/run_pipeline.py
```

생성 결과는 다음 폴더에 저장합니다.

```text
AI/data/generated/worries/persona_situation_panel/persona1000_situation13_s3407/
```

출력 파일은 `personas.jsonl`, `generated_worries.jsonl`,
`quality_judgments.jsonl`, `candidate_attempts.jsonl`, `failed_rows.jsonl`입니다.
중단된 생성은 `--resume`으로 이어서 실행합니다.

고민 생성이 끝나면 별도 단계에서 원문을 읽고 감정과 상황을 분류합니다.

```powershell
python -X utf8 AI/data_pipeline/label_extraction/run_worry_labeling.py
```

라벨 결과는 `AI/data/labeled/worries/persona_situation_panel/` 아래에 저장됩니다.
자세한 파일 구성과 재개 방법은 [라벨 추출 안내](../label_extraction/README.md)를 참고하세요.

## 요약과 라벨만 JSON으로 내보내기

라벨 단계의 `all_results.jsonl` 또는 `label_checkpoint.jsonl`에서 식별자, 고민 원문, 요약, 감정·상황 라벨만 JSON 배열로 내보낼 수 있습니다.

```powershell
python -X utf8 AI/data_pipeline/worry_generation/export_compact_json.py `
  AI/data/labeled/worries/persona_situation_panel/persona1000_situation13_s3407/all_results.jsonl `
  AI/data/labeled/worries/persona_situation_panel/persona1000_situation13_s3407/compact.json
```

Nemotron 페르소나 수집과 연령대별 균형 표본 생성 과정은 [초기 생성 실험](nemotron_generation/README.md)에 있습니다.
## 다른 페르소나 데이터 사용

`run_pipeline.py --input`은 CSV, JSON 배열, JSONL을 지원합니다. 다른 컬럼명은
`--column-map` JSON으로 persona_id/persona_summary에 매핑합니다. 인구통계 메타데이터는
선택 사항이며 `--num-personas`와 서로 다른 `--id-prefix`를 명시하면 작은 데이터셋이나
여러 데이터셋을 구분할 수 있습니다. 입력 내용이 달라졌다면 새 출력 폴더를 사용합니다.
상세 실행 및 최종 검색 번들 연결은 [데이터셋 파이프라인 안내](../../retrieve_emb/DATASET_PIPELINE.md)를 참고합니다.
