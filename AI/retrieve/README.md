# 비슷한 고민에서 명언 찾기

입력과 비슷한 고민을 먼저 찾고, 그 고민에 적합하다고 판정된 명언만 모아 순위를 매깁니다. 초기 노트북의 `run_final_hybrid_rag`에서 쓰던 규칙을 Python 함수와 CLI로 옮겼습니다.

## 처리 순서

1. 입력 원문을 임베딩하고 코사인 유사도가 높은 고민 50개를 찾습니다.
2. 각 고민의 `safe_quote_ids`를 합쳐 명언 후보를 만듭니다.
3. 입력 고민의 요약(`summary` 또는 `case`)과 각 명언이 어울리는 상황(`case`)을 비교합니다.
4. 두 유사도와 라벨 일치도, 명언을 지지하는 고민 수를 반영해 상위 5개를 반환합니다.

실행 전에는 적합성 평가를 통해 고민마다 승인된 명언 ID를 준비해야 합니다. 각 명언에는 원문 `quote`와 고유한 `quote_id`가 필요합니다. [승인 연결과 인덱스 생성](../retrieve_emb/README.md)

## 기본 점수

| 지표 | 반영 방식 |
| --- | --- |
| 명언에 연결된 고민 중 원문 코사인 유사도 최댓값 | × 0.5 |
| 입력 요약과 명언의 적용 상황 사이의 코사인 유사도 | × 0.5 |
| 같은 명언을 지지한 추가 고민 수 | (연결된 고민 수 − 1) × 0.05 |
| 행동 라벨 일치 | +0.1 (최대 한 번) |
| 공통 상황 라벨 | 라벨당 +0.1 |
| 공통 감정 라벨 | 라벨당 +0.1 |
| 해결책 라벨 일치 | +0.1 (최대 한 번) |

점수는 여러 항을 합한 값이므로 1을 넘을 수 있습니다. 빈 라벨에는 가산점을 주지 않고, 같은 고민에서 같은 명언이 여러 번 등장해도 한 표로 셉니다. 반올림 전 점수로 정렬하며 동점이면 `quote_id`의 문자열 순서를 따릅니다.

## 파일과 입력

- `rerank.py`: 임베딩 검색, 후보 제한, 점수 계산, `RerankConfig`
- `case_label_rerank.py`: 상황 설명 간 코사인 유사도와 공통 라벨 가산점 계산
- `judge_quote_worry_pairs.py`: 명언별 상위 10개 후보의 적합성 평가와 직접 인용 응답 생성
- `render_worry_judge_review.py`: 쌍별 Judge 결과를 Worry 중심 HTML로 재구성
- `records.py`: legacy JSON/Python list 문자열과 현재 라벨 형식 정규화
- `run_rerank.py`: CSV, JSON 배열, JSONL 파일 입출력과 로컬 모델 로드
- `tests/test_rerank.py`: 수식, 후보 제한, 누락값, 현재 스키마 호환 검증

DB Worry 필수 필드: `worry`, `safe_quote_ids` (빈 후보는 `[]`).
Quote 필수 필드: `quote_id`, `quote`, `case` 또는 `summary`.
Query 필수 필드: `worry`, `case` 또는 `summary` (중첩 `understanding.summary`도 지원).
알 수 없는 safe Quote ID, 중복 Quote ID, 빈 본문/case는 오류로 처리합니다.

라벨은 선택 사항입니다. Emotion/Situation은 이전 형식의 배열, 현재 primary/secondary 객체,
중첩 `understanding`, 생성 결과의 평탄화 필드를 지원합니다. 입력 `target_situation`은
검증 목표이므로 검색 라벨로 사용하지 않습니다. Quote에 Emotion이 없으면 해당 보너스는 0입니다.
현재 `intervention.actions[].direction`은 Behavior 집합으로 비교하며 최대 한 번 가산합니다.
Action target은 legacy 점수에 없으므로 사용하지 않습니다.

`실패/좌절`은 `실패/미달`로 정규화합니다. Solution은 legacy끼리 비교할 때 9개 구분을
유지합니다. 한쪽이 v2 support_strategy이면 migration_v2의 대응 관계에 따라 Motivation /
Hope Induction을 HOPE_MOTIVATION으로, Normative Guidance / Reality Check를
GROUNDING_GUIDANCE로 묶는 등 7개 전략으로 비교합니다. legacy `direction` 열도 지원합니다.

## 실행

NumPy와 기존 임베딩 라이브러리 sentence-transformers를 사용합니다. CLI는 로컬에 준비된
모델 디렉터리를 요구합니다. Legacy 모델은 `BAAI/bge-m3`였습니다. 예시 경로는 실제 준비한
파일 및 모델 경로로 지정합니다. 출력은 Query별 점수 내역이 포함된 JSONL입니다.

```powershell
python -X utf8 AI/retrieve/run_rerank.py `
  --worries path/to/worries_with_safe_ids.jsonl `
  --quotes path/to/labeled_quotes.jsonl `
  --queries path/to/queries.jsonl `
  --model-dir path/to/local/bge-m3 `
  --output AI/data/retrieved/worry_quote_results.jsonl
```

`--config weights.json`으로 `RerankConfig` 필드를 재정의할 수 있습니다.
예: `{"candidate_worries": 30, "top_k": 10, "vote_bonus": 0.02}`.
출력 파일이 존재하면 덮어씁니다. DB 임베딩은 엔진 초기화 시 한 번 계산해 메모리에 보관합니다.

## 고민 요약과 명언의 적용 상황 비교

새 임베딩 실험은 `case_label_rerank.py`를 사용합니다. Worry `summary`와 Quote `case`의
코사인 유사도를 base 점수로 두고, Situation과 Emotion은 공통 라벨당 `+0.1`,
Behavior와 Solution은 하나 이상 일치할 때 각각 `+0.1`을 더합니다. 한쪽에 없는 라벨에는
보너스를 주지 않습니다. 후보 임베딩과 숫자 실험 노트북은 `AI/retrieve_emb`에 있습니다.

명언별 top 10을 Judge하려면 임베딩 노트북에서 grouped JSONL을 저장한 뒤 실행합니다.
각 pair는 적절 여부, 판단 근거, 위험 플래그, 정확한 직접 인용, 사용자에게 건넬 응답을
생성합니다. 중단된 실행은 `--resume`으로 이어간다.

```powershell
python -X utf8 AI/retrieve/judge_quote_worry_pairs.py --max-samples 10
python -X utf8 AI/retrieve/judge_quote_worry_pairs.py --resume
```

```python
from AI.retrieve import HybridRetriever, RerankConfig

retriever = HybridRetriever(worries, quotes, encoder, RerankConfig(top_k=5))
result = retriever.search(query)
```

```powershell
python -X utf8 -m pytest AI/retrieve/tests -q
```

## 최종 검색 인덱스

최종 검색 인덱스는 Judge 승인 Quote가 하나 이상인 Worry만 포함합니다. 원본 Worry
12,647개 중 승인 연결이 없는 675개를 제외하고 11,972개를 사용합니다. Worry 원문과
Quote case는 Android 앱과 같은 `embeddinggemma-300m-Q4_0.gguf`의 document prompt로
임베딩하며, 서비스의
입력 Worry와 입력 case는 반드시 query prompt로 임베딩해야 합니다.

- query: `task: search result | query: {content}`
- document: `title: none | text: {content}`

```powershell
python -X utf8 AI/retrieve_emb/build_embeddinggemma_index.py
```

결과는 `AI/data/retrieved/worry_quote_index/embeddinggemma_android_q4_v1/`에 저장됩니다.
`worries.jsonl`에는 `safe_quote_ids`가 병합된 검색 DB가, `quotes.jsonl`에는 Quote
레코드가 들어 있습니다. `worry_embeddings.npy`와 `quote_case_embeddings.npy`의 행은
각 JSONL의 행 순서와 정확히 대응합니다. 제외된 Worry는 `dropped_worries.jsonl`,
모델·프롬프트·원본 해시·벡터 차원은 `manifest.json`에서 확인합니다.
`worry_embedding_index.json`과 `quote_embedding_index.json`에는 ID와 벡터 행 번호의
양방향 매핑이 들어 있습니다. Android 배포 파일은 이 폴더를 직접 복사하지 않고
`AI/retrieve_emb/export_android_index.py`로 생성합니다.

런타임 prompt와 Ollama 호출 구현은 `embeddinggemma.py`를 공용으로 사용합니다.
인덱스 생성은 배치별 상태 JSON을 기록하므로 중단 후 같은 명령으로 재개할 수 있습니다.
manifest의 `model_artifact.sha256`은 앱 GGUF와 동일한지 확인하는 기준입니다.

## 원문 입력부터 후보 추천까지

`FinalWorryQuotePipeline`은 `gemma4:26b`로 고민의 요약·감정·상황을 추출합니다. EmbeddingGemma로 원문과 요약을 각각 임베딩하고 원문이 비슷한 고민 50개를 찾습니다. 이후 고민 원문 간 유사도, 요약과 명언 적용 상황 간 유사도, 지지하는 고민 수, 상황·감정 일치 점수로 상위 5개를 정합니다. [Python 구현](final_pipeline.py)

```python
from retrieve import FinalWorryQuotePipeline

pipeline = FinalWorryQuotePipeline()
result = pipeline.recommend("요즘 일이 자꾸 밀려서 불안해요.")
top5 = result["retrieval"]["top_matches"]
```

실행 시 라벨 추출용 `gemma4:26b`와 인덱스에 기록된 EmbeddingGemma 모델을 Ollama에서 사용할 수 있어야 합니다. 모델 없이 점수식과 최종 선택을 먼저 살펴보려면 [추천 예제](../selection_example.py)를 실행하세요.
