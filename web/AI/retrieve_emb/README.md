# Offline retrieval index and embedding experiments

새 파일이나 다른 데이터셋으로 실행하는 절차는 [DATASET_PIPELINE.md](DATASET_PIPELINE.md)를 참고한다.
`run_dataset_pipeline.py`는 여러 labeled Worry/Quote 파일을 받아 Judge부터 Android 번들까지 처리한다.

이 디렉터리는 임베딩 생성, Judge 후보 구성, 최종 검색 인덱스 빌드와 배포 형식
내보내기를 담당한다. 실제 서비스 점수 계산과 입력 Worry 추천 로직은 `AI/retrieve`에
있다. 클러스터링 코드는 검색 구조를 결정하기 위한 실험이며 운영 인덱스의 필수 단계가
아니다.

## 현재 운영 경로

```text
run_worry_quote_full.py
  -> safe_quote_ids_by_worry.jsonl
  -> build_embeddinggemma_index.py
  -> AI/data/retrieved/worry_quote_index/embeddinggemma_android_q4_v1/
  -> export_android_index.py
  -> AI/data/retrieved/android_index/embeddinggemma_android_q4_v1/
```

- `build_embeddinggemma_index.py`: 승인 Quote가 없는 Worry를 제외하고 최종 NumPy 인덱스 생성
- `export_android_index.py`: 최종 인덱스를 Android용 slim JSONL + raw Float32 번들로 변환
- `run_worry_quote_full.py`: Worry별 Quote 후보 50개 전체 Judge 및 안전 연결 생성
- 나머지 cluster/masking 파일: 운영과 분리된 검색 후보 실험

## 파일

- `quote_candidates.py`: case cosine 상위 N개 후보 선택과 규모 비교
- `inspect_quote_worry_candidates.ipynb`: 후보 수 비교, 명언별 후보 검토, 선택적 임베딩
- `cluster_worries.py`: 저장된 Worry 임베딩으로 군집별 Judge 커버리지 분석
- `evaluate_cluster_quote_pool.py`: 군집 공통 Quote 후보 50개의 기존 승인 연결 보존율 측정
- `compare_multiview_clusters.py`: summary와 Situation/Emotion 혼합 군집 비교
- `mask_worry_text.py`: 원문의 고유명사·분야명·구체 숫자를 가리고 감사용 HTML 생성
- `embed_masked_worries.py`: 가린 원문을 Ollama로 별도 임베딩 (중단 후 재개 가능)
- `evaluate_masked_raw_clusters.py`: 가린 원문 군집의 기존 승인 연결 보존율 비교
- `tests/test_quote_candidates.py`: case 유사도 후보 수와 동점 정렬 검증

## 최종 EmbeddingGemma 인덱스

먼저 Android 앱이 사용하는 GGUF를 Ollama에 등록한다.

```powershell
ollama create embeddinggemma-android-q4 -f AI/retrieve_emb/compatibility/Modelfile.android_q4
```

```powershell
python -X utf8 AI/retrieve_emb/build_embeddinggemma_index.py
```

결과 폴더의 `worry_embedding_index.json`과 `quote_embedding_index.json`은 각 ID와
`.npy` 행 번호의 양방향 매핑을 저장한다. JSONL 순서만으로 벡터를 식별하지 않는다.
빌드 명령을 다시 실행해도 입력 digest가 같으면 기존 임베딩을 재사용한다.

## Android 검색 번들

```powershell
python -X utf8 AI/retrieve_emb/export_android_index.py
```

기본 출력은 `AI/data/retrieved/android_index/embeddinggemma_android_q4_v1/`이다.

```text
manifest.json
worries.jsonl
quotes.jsonl
worry_ids.json
quote_ids.json
worry_embeddings.f32
quote_case_embeddings.f32
```

`worries.jsonl`은 Persona와 생성 과정 필드를 제거하고 `id`, `embedding_row`, 원문,
summary, 라벨, `safe_quote_ids`만 보관한다. 벡터 파일은 little-endian float32이며
행렬 shape, prefix, ID 목록과 파일 SHA-256은 manifest에 기록한다.

현재 기본 벡터는 Android의 `embeddinggemma-300m-Q4_0.gguf` 파일을 Ollama에 직접
등록해 생성한다. manifest에 GGUF SHA-256을 기록하며, exporter는
`target_runtime_compatibility: model-aligned-runtime-unverified`를 기록한다. 모델
파일은 같지만 Android llama.cpp의 tokenizer/pooling 결과는 실제 기기에서 한 번 더
검증해야 한다.

## 임베딩 런타임 호환성 검사

`compare_embedding_runtimes.py`는 동일 문장의 벡터 cosine, Worry Top-50 겹침,
최종 Quote Top-5 겹침을 측정한다. 결과는
`AI/data/experiments/embedding_compatibility/`에 저장한다.

기존 Ollama BF16과 Android Q4를 100개 Worry로 비교한 결과는 호환 불가였다.

| 항목 | 결과 |
|---|---:|
| 원문 Query cosine 평균 | 0.001 |
| Case Query cosine 평균 | 0.009 |
| Worry Top-50 평균 겹침 | 0.46% |
| Quote Top-5 평균 겹침 | 12.4% |
| 순서까지 동일한 Top-5 | 0% |

따라서 이전 `embeddinggemma_v1`은 비교 기록으로만 보존하고, 앱과 Python 기본 검색은
`embeddinggemma_android_q4_v1`을 사용한다. Q4 인덱스를 같은 Q4 런타임으로 다시
검사한 결과 벡터, Top-50, Top-5가 모두 100% 일치했다.

이전 BF16 결과의 보관 위치는 `AI/data/retrieved/archive/embeddinggemma_bf16_v1/`이다.
최종 산출물 목록은 `AI/data/retrieved/README.md`와 `CURRENT.json`에서 확인한다.
비교 스크립트 기본 출력은 `android_q4_self_check.json`이며 BF16 실패 보고서를 덮어쓰지 않는다.

## 후보 및 rerank 규칙

모든 Worry `summary`와 Quote `case`를 한 번씩 임베딩한다. 각 명언에서 case cosine
상위 N개를 먼저 고르며 Situation을 hard filter로 사용하지 않는다. 이후 실제 점수 계산은
`AI/retrieve/case_label_rerank.py`가 담당한다. Case cosine을 base 점수로 사용하고,
Situation·Emotion·Behavior·Solution의 공통 라벨에 가산점을 준다.

현재 노트북 비교값은 명언당 `20/50/100/200/500`개이며 선택값은 500개다.
명언의 `case`와 Worry의 `summary`는 Ollama `qwen3-embedding:8b`로 임베딩한다.
임베딩은 별도 `.npz`에 저장되며, 후보 선정과 rerank는 이를 재사용한다.

이 결과는 최종 안전 연결이 아니라 임베딩 및 Judge에 넣을 실험 후보군이다. 승인된
연결을 production에서 사용하려면 Worry별 `safe_quote_ids`로 역색인한 뒤
`AI/retrieve/run_rerank.py`에 입력한다.

노트북은 선택한 설정의 결과를 pair 단위 JSONL과 명언별 top-k grouped JSONL로
저장한다. 마지막 셀에서 `RUN_JUDGE=True`로 바꾸면
`AI/retrieve/judge_quote_worry_pairs.py`를 실행한다.

## Worry 군집 분석

`cluster_worries.py`는 저장된 임베딩을 읽어 Worry 전체를 50개와 100개 군집으로
나눈다. 다시 임베딩하지 않는다. 각 군집의 후보 진입률과 Judge 승인률, 주요
Situation, 대표 Worry 원문을 비교한다. 검증 실패는 후보 진입에 포함하지만
승인에는 포함하지 않는다.

```powershell
python -X utf8 AI/retrieve_emb/cluster_worries.py
```

결과는 `AI/data/retrieved/quote_worry_candidates/worry_clusters_n500_top50/`의
`review.html`, `summary.json`, `assignments_k50.jsonl`, `assignments_k100.jsonl`에
저장된다. 군집은 탐색용 묶음이며 안전 연결 자체를 만들거나 변경하지 않는다.

군집별 공통 Quote 50개 후보를 만들고 기존 Judge 승인 쌍의 보존율을 확인하려면:

```powershell
python -X utf8 AI/retrieve_emb/evaluate_cluster_quote_pool.py
```

`quote_pool_evaluation_top50.json`은 군집 50/100개, case cosine 단독/상황 기대
가산점 적용을 비교한다. `quote_pools_k50_top50.json`과
`quote_pools_k100_top50.json`에는 실제 후보 ID가 저장된다. 이 보존율은 기존에
승인된 쌍에 대한 후보 재현율이지 새 쌍의 Judge 승인율은 아니다.

라벨을 군집 입력에 약하게 섞는 실험은 다음 명령으로 재현한다. Summary-only,
Situation 가중치 5/10/15/30%, Situation+Emotion 조합을 50/100개 군집에서
비교하며, 재임베딩과 Judge 호출은 하지 않는다.

```powershell
python -X utf8 AI/retrieve_emb/compare_multiview_clusters.py
```

`AI/data/retrieved/quote_worry_candidates/worry_clusters_multiview_n500_top50/`
안에 `comparison.html`, `comparison.json`, 실험별 군집 배정과 Quote 후보 목록을
저장한다. 실루엣 점수는 동일한 summary 공간에서 측정하여 라벨 가중치가
내용상 응집도를 얼마나 바꾸는지 비교한다.

## 가린 원문 군집 실험

`kiwipiepy`의 고유명사 태그와 영문 토큰, 숫자 패턴으로 원문의 구체 표현을
`[명칭]`/`[숫자]`로 대체한다. `AI`, `웹툰` 같은 분야 단어도 가린다.
형태소 분석 기반 휴리스틱이므로 개인정보 비식별화를 보장하지 않는다.

```powershell
python -m pip install kiwipiepy
python -X utf8 AI/retrieve_emb/mask_worry_text.py
python -X utf8 AI/retrieve_emb/embed_masked_worries.py
python -X utf8 AI/retrieve_emb/evaluate_masked_raw_clusters.py
```

Ollama에서 `qwen3-embedding:8b`를 실행한 상태여야 한다. 결과는
`AI/data/retrieved/quote_worry_candidates/worry_clusters_masked_raw/`에 저장된다.
`mask_audit.html`에서 실제 대체 표현을 확인하고, `comparison.html` 또는
`comparison.json`에서
summary 기준 실험과 승인 쌍 보존율을 비교한다. 이 평가는 기존 summary 후보로
Judge를 거친 연결에 조건부이며 새 후보의 승인율은 측정하지 않는다.

현재 결과(군집당 Quote 50개): 100개 군집에서 가린 원문만 사용하면 승인 쌍
보존율 69.5%, Situation 10%를 섞으면 75.4%다. 동일 조건의 summary 입력은
각각 73.5%, 76.6%였다. 원문 기반 검색을 production에 적용하기 전에는
마스킹 표본과 새 후보의 Judge 품질을 추가로 검토해야 한다.

## Worry 기준 top-50 Judge pilot

기존 summary-case 임베딩과 라벨 가산점으로 262개 Quote 전체를 Worry마다
리랭킹한다. 상황 라벨별로 고르게 뽑은 100개 Worry의 상위 50개씩을
Judge에 전달한다. 기존 명언 기준 후보 실험과 입력 방향이 다르므로 별도
`judge_worry_quote_pilot.py`가 같은 Judge 프롬프트와 모델을 사용한다.

```powershell
python -X utf8 AI/retrieve_emb/build_worry_quote_pilot.py
python -X utf8 AI/retrieve_emb/judge_worry_quote_pilot.py
```

중단 후에는 두 번째 명령에 `--resume`을 붙인다. 입력 쌍과 체크포인트는
`AI/data/retrieved/quote_worry_candidates/worry_quote_top50_pilot100/`에
저장된다. 실행 중 진행량은 `judged/checkpoints/`의 JSON 파일 수로 확인한다.
완료 후 `judged/statistics.json`의 `rank_yield`에서 top 5/10/20/30/40/50까지
추가되는 승인 연결과 연결된 Worry 수를 확인한다.
`judged/review_by_worry.html`은 Worry별 승인 수 분포, 승인 명언과 전체 판정을
검색·정렬해서 볼 수 있는 독립형 검토 화면이다. 다른 Judge 실행 결과에도
다음 명령으로 다시 생성할 수 있다.

```powershell
python -X utf8 AI/retrieve/render_worry_judge_review.py AI/data/retrieved/quote_worry_candidates/worry_quote_top50_pilot100/judged
```

## 전체 Worry별 top-50 실행

`run_worry_quote_full.py`는 모든 Worry에 대해 262개 Quote를 리랭킹하고 상위
50개씩 Judge한다. 후보를 한꺼번에 메모리나 거대한 JSONL로 만들지 않고 Worry별로
계산한다. 판정 결과는 `checkpoints/<sample_id>.jsonl`에 쌍마다 추가하고,
중단 시 저장된 순위 다음부터 재개한다. 같은 입력·임베딩·랭킹·프롬프트·모델
설정인지 확인하며 한 번에 두 프로세스가 실행되지 않도록 잠근다.

```powershell
python -X utf8 AI/retrieve_emb/run_worry_quote_full.py --prepare-only
python -X utf8 AI/retrieve_emb/run_worry_quote_full.py --resume
```

기본 결과 폴더는 `AI/data/retrieved/quote_worry_candidates/worry_quote_top50_full/`이다.
`progress.html`을 브라우저에서 열면 완료 Worry/쌍 수, 승인·실패 수, 처리
속도와 예상 잔여 시간을 30초마다 갱신해서 볼 수 있다. `progress.json`도
같은 내용을 제공한다. 소량 실행은 `--resume --max-pairs 10`으로 가능하며
다음 `--resume`에서 이어진다. Judge 실패가 5쌍 연속이면 멈추고 `error.log`를
남긴다. 완료 시 `approved_pairs.jsonl`과 `safe_quote_ids_by_worry.jsonl`을 만든다.
현재 규모는 12,647 × 50 = 632,350쌍으로, 기존 Judge 속도 기준 연속 실행에
약 8~9일이 걸릴 수 있다. PC와 Ollama를 켜두어야 한다.

```powershell
python -X utf8 -m pytest AI/retrieve_emb/tests -q
```
