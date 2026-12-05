# Pipeline configs

`gemma4.json`이 현재 기본 실행 설정입니다.

- `models.generation`: 걱정 생성 backend와 모델
- `models.analysis`: 생성 걱정 분석·라벨링 backend와 모델
- `models.finetuning`: 파인튜닝 config와 맞춰야 하는 모델 기록
- `worry_generation`: Nemotron age × Situation cell 크기, seed, 출력 root, 재시도 설정
- `worry_analysis`: 입력·출력 경로, schema, decoding 설정
- `training_data`: labeled 입력과 검증된 processed 학습·평가 출력 경로

생성·분석은 `backend=ollama`, `name_or_path=gemma4:26b`를 사용합니다.
`ollama_url`, `num_ctx`, `keep_alive`, `enable_thinking`도 역할별로 설정합니다.
현재 데이터 생성에서는 JSON 토큰이 thinking에 의해 잘리지 않도록
`enable_thinking=false`를 사용합니다.

기본 생성은 고정 persona·Emotion 조건을 사용하지 않고, 6개 연령대 × 13개
Situation을 균형 배정한 뒤 blind v2 labeling까지 수행합니다. `--backend`와
`--model` CLI 옵션으로 실행 시 설정을 덮어쓸 수 있습니다.
파인튜닝 모델은 별도로 Hugging Face `google/gemma-4-E2B-it` revision을
고정합니다.
