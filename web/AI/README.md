# AI workspace

전체 흐름은 [프로세스 시각화 안내](docs/process_guide.html)에서 확인한다. 데이터 구축, 실시간 추천,
새 데이터 추가 경로와 단계별 코드 및 산출물을 함께 볼 수 있다.

생성, 라벨 추출, 평가 및 관련 실험 코드는 `AI/data_pipeline` 아래에 묶는다.
학습 코드와 데이터는 각각 `AI/finetuning`, `AI/data`에 별도로 둔다.

| 경로 | 역할 |
|---|---|
| `data_pipeline/common/` | HF/Ollama 추론, 모델 레지스트리, 파싱 및 평가 공용 코드 |
| `data_pipeline/configs/` | 공용 모델 및 데이터 파이프라인 설정 |
| `data_pipeline/worry_generation/` | Persona x Situation 걱정 생성, 검증, 필터링, HTML 검토 |
| `data_pipeline/label_extraction/` | 독립 라벨 추출 프롬프트와 학습 데이터 준비 도구 |
| `data_pipeline/future_worry/` | context, temporal, future-worry 실험 |
| `data_pipeline/evaluate/` | 라벨 및 생성 결과 평가 도구 |
| `data_pipeline/tests/` | 위 파이프라인들의 통합 테스트 |
| `retrieve/` | 최종 입력 Worry 분석, 안전 Quote 후보 집계 및 Top 5 추천 |
| `retrieve_emb/` | 오프라인 임베딩/Judge 인덱스 생성, Android 번들 export, 과거 후보 실험 |
| `data/retrieved/worry_quote_index/` | Python 런타임용 최종 NumPy 검색 인덱스 |
| `data/retrieved/android_index/` | 모바일 전달용 slim JSONL + raw Float32 검색 번들 |

대표 명령:

```powershell
python -X utf8 AI/data_pipeline/check_models.py
python -X utf8 AI/data_pipeline/worry_generation/run_pipeline.py --prepare-only
python -X utf8 AI/data_pipeline/label_extraction/tools/worries.py --help
python -m pytest AI/data_pipeline/tests AI/finetuning/tests -q
```

퇴역한 이전 generate, semantic, legacy 코드는 `AI/archive/data_pipeline_retired/`에
재현 기록으로만 보관한다.
