# 고민 생성과 라벨 추출 설정

기본 설정은 [gemma4.json](gemma4.json)에 있습니다. 고민 생성과 라벨 추출에는 Ollama의 `gemma4:26b`를 사용합니다. 두 작업의 모델과 컨텍스트 길이는 따로 조정할 수 있습니다.

| 설정 | 용도 |
| --- | --- |
| `models.generation`, `models.analysis` | 각 작업의 모델, 백엔드, Ollama 주소, 컨텍스트 길이와 모델 유지 시간 |
| `models.finetuning` | 학습에 사용할 `google/gemma-4-E2B-it`의 모델 ID와 고정 리비전 |
| `worry_generation` | 연령대와 상황별 표본 수, 시드, 출력 폴더, 재시도 횟수 |
| `worry_analysis` | 입력·출력 경로, 라벨 스키마, 디코딩 설정 |
| `training_data` | 라벨을 붙인 원본과 검증을 거친 학습·평가 파일 경로 |

연령 균형 실험에서는 6개 연령대와 13개 상황을 조합하고, 생성한 고민을 읽어 감정 라벨을 붙입니다. 생성 단계에서 감정을 미리 정하지 않습니다. JSON 응답을 끝까지 받을 수 있도록 기본값은 `enable_thinking=false`입니다. 지원하는 CLI에서는 `--backend`와 `--model`로 실행할 모델을 바꿀 수 있습니다.
