# 최종 검색 산출물

현재 기준은 **embeddinggemma_android_q4_v1**입니다. Android에 전달할 때는 아래
`android_index`의 해당 버전 폴더 전체를 사용합니다. 기계가 읽는 경로 목록은
[CURRENT.json](CURRENT.json)에 있습니다. 모든 경로는 이 디렉터리 기준입니다.

## 사용할 산출물

| 용도 | 위치 | 내용 |
|---|---|---|
| Android 전달 | [android_index/embeddinggemma_android_q4_v1](android_index/embeddinggemma_android_q4_v1/) | slim JSONL, ID 목록, little-endian Float32, manifest |
| Python 검색 | [worry_quote_index/embeddinggemma_android_q4_v1](worry_quote_index/embeddinggemma_android_q4_v1/) | 전체 메타데이터, NumPy 벡터, ID 매핑, manifest |
| 승인 연결의 기준 | [safe_quote_ids_by_worry.jsonl](quote_worry_candidates/worry_quote_top50_full/safe_quote_ids_by_worry.jsonl) | Worry별 Judge 승인 Quote ID |
| 승인 판단 근거 | [worry_quote_top50_full](quote_worry_candidates/worry_quote_top50_full/) | 체크포인트, 승인 쌍, 진행/검토 자료 |

Q4 인덱스 규모: Worry 11,972개, Quote 262개, 승인 연결 160,140개, 벡터 차원 768.
승인 연결이 없는 Worry 675개는 Python 인덱스의 dropped_worries.jsonl에 기록되어 있습니다.

## Android에 전달할 파일

```text
android_index/embeddinggemma_android_q4_v1/
  manifest.json
  worries.jsonl
  quotes.jsonl
  worry_ids.json
  quote_ids.json
  worry_embeddings.f32
  quote_case_embeddings.f32
```

모델은 별도로 준비합니다. 이 번들에는 GGUF가 없습니다.
manifest의 model_artifact.sha256으로 앱 GGUF와 동일한지 확인합니다.
모델명: embeddinggemma-300m-Q4_0.gguf.
JSONL의 embedding_row와 ID 파일은 벡터와 함께 관리합니다. 일부 파일만 다른 버전으로
교체하지 않습니다. manifest에는 전달 파일 SHA-256이 기록돼 있습니다.

## 검증 상태

- 앱의 Q4 GGUF를 Ollama에 등록하여 corpus를 재임베딩했습니다.
- [BF16/Q4 혼용 비교](../../data/experiments/embedding_compatibility/android_q4_vs_ollama_bf16.json):
  기존 BF16 corpus와 Q4 query의 Top-50 겹침 0.46%, Top-5 겹침 12.4%.
- [Q4 자체 재현 검사](../../data/experiments/embedding_compatibility/android_q4_self_check.json):
  같은 Ollama Q4 실행끼리 100개 표본에서 Top-50/Top-5 일치.
- Android native 실행과의 일치는 아직 검증하지 않았습니다.
  `model-aligned-runtime-unverified`는 모델 파일 일치, 기기 런타임 미검증이라는 뜻입니다.
  자체 재현율은 추천 정확도나 Android 호환성 통과율이 아닙니다.

## 재생성과 사용

저장소 루트에서 실행합니다. 기존 입력과 임베딩 상태가 같으면 build는 벡터를 재사용합니다.

```powershell
python -X utf8 AI/retrieve_emb/build_embeddinggemma_index.py
python -X utf8 AI/retrieve_emb/export_android_index.py
```

최종 입력 테스트: `AI/retrieve/final_worry_quote_pipeline_test.ipynb`.
새 커널에서 첫 셀부터 실행하면 현재 Q4 기본 인덱스를 사용합니다.
모델 등록, 입력 프롬프트, 상세 실행 방법은 `AI/retrieve_emb/README.md`를 참고합니다.

## 이전 결과와 실험

- [archive/embeddinggemma_bf16_v1](archive/embeddinggemma_bf16_v1/): 이전 BF16 Python 인덱스,
  Android 테스트 번들, 당시 실행 출력이 포함된 노트북. 현재 앱 Query와 혼용하지 않습니다.
- `quote_worry_candidates/judged_top10`, `judged_top50_N500`: 이전 명언 중심 매칭 실험.
- `quote_worry_candidates/worry_quote_top50_pilot100`: 전체 실행 전 pilot.
- `quote_worry_candidates/worry_clusters_*`: 군집/마스킹 비교 실험.
- `quote_worry_candidates/embeddings`: 후보 생성용 임베딩 캐시. 최종 Q4 앱 번들과 다릅니다.

실험과 Judge의 원래 경로는 재현 스크립트가 사용하므로 유지합니다. 이 파일들은 앱에
전달하지 않습니다. 승인 링크나 Judge 체크포인트를 지우면 결과 근거와 재개 정보가 사라집니다.

정리 시 BF16 `.npy`가 다른 프로세스에 열려 있어 Python 원본 폴더
`worry_quote_index/embeddinggemma_v1/`는 온전한 상태로 유지했습니다.
archive의 python_index는 해시를 대조한 사본입니다. 사용 중인 커널을 종료한 후
중복 원본을 제거할 수 있으며, 현재 기본 검색은 Q4 폴더를 사용합니다.
