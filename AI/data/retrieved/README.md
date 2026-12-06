# 검색 인덱스와 Android 번들

최종 인덱스 `embeddinggemma_android_q4_v1`에는 고민 11,972개와 명언 262개를 잇는 승인 연결 160,140개가 들어 있습니다. 벡터는 768차원입니다. 승인된 명언이 하나도 없는 고민 675개는 인덱스에서 제외하고 `dropped_worries.jsonl`에 기록했습니다.

다음은 로컬에서 데이터를 생성했을 때의 경로입니다. 경로는 모두 `AI/data/retrieved/`를 기준으로 합니다.

| 용도 | 생성 위치 | 내용 |
| --- | --- | --- |
| Android 앱 | `android_index/embeddinggemma_android_q4_v1/` | 검색용 JSONL, ID 목록, Float32 벡터, 매니페스트 |
| Python 검색 | `worry_quote_index/embeddinggemma_android_q4_v1/` | 전체 메타데이터, NumPy 벡터, ID와 행 번호 대응표 |
| 승인 근거 | `quote_worry_candidates/worry_quote_top50_full/` | 평가 체크포인트, 승인된 고민·명언 쌍, 고민별 명언 목록 `safe_quote_ids_by_worry.jsonl` |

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

모델 파일 `embeddinggemma-300m-Q4_0.gguf`는 별도로 준비합니다. 매니페스트의 `model_artifact.sha256`으로 앱의 모델과 대조할 수 있습니다. JSONL의 `embedding_row`, ID 목록, 벡터는 같은 버전을 사용합니다.

## Q4를 선택한 근거

기존 BF16 인덱스를 Android용 Q4 질의 벡터로 검색했을 때 상위 고민 50개의 겹침은 0.46%, 상위 명언 5개의 겹침은 12.4%였습니다. 그래서 앱의 GGUF를 Ollama에 등록해 전체 인덱스를 다시 만들었습니다. 같은 Ollama Q4 환경에서 반복하자 표본 100개의 두 목록이 모두 일치했습니다.

Android 네이티브 런타임과의 일치 여부는 별도 검증이 필요합니다. 매니페스트의 `model-aligned-runtime-unverified`는 같은 모델 파일을 사용했다는 뜻입니다. [임베딩 호환성 비교 코드](../../retrieve_emb/compare_embedding_runtimes.py)

## 재생성과 사용

저장소 루트에서 실행합니다. 기존 입력과 임베딩 상태가 같으면 build는 벡터를 재사용합니다.

```powershell
python -X utf8 AI/retrieve_emb/build_embeddinggemma_index.py
python -X utf8 AI/retrieve_emb/export_android_index.py
```

모델 등록과 인덱스 생성 조건은 [임베딩 실험 안내](../../retrieve_emb/README.md)에 있습니다. 명언 중심 후보 실험(`judged_top10`, `judged_top50_N500`), 고민 100건 파일럿(`worry_quote_top50_pilot100`), 군집·마스킹 비교(`worry_clusters_*`)는 최종 번들을 만들기 전에 사용한 실험입니다. 이전 BF16 인덱스는 개발용 보관본 `archive/embeddinggemma_bf16_v1/`에서 구분해 관리합니다.
