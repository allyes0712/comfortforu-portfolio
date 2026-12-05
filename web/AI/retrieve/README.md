# Worry-Quote Retrieval

Legacy `AI/archive/data_pipeline_retired/semantic/final_pipeline.ipynb`의
`run_final_hybrid_rag`(cell 9, 14) 규칙을 함수와 CLI로 분리했다.
원본 노트북과 실험 코드는 archive에 보존한다.

## 처리 순서

1. 입력 Worry 원문과 DB Worry 원문의 cosine similarity로 상위 50개를 검색한다.
2. 해당 Worry들의 `safe_quote_ids`를 합쳐 Quote 후보를 만든다.
3. 입력 Worry의 `summary`/`case`와 후보 Quote의 `case`를 비교한다.
4. 유사도, 투표수, 라벨 일치를 합산해 상위 5개를 반환한다.

`safe_quote_ids`는 이전 매칭/Judge에서 검증한 연결을 입력받는 필드다.
이 모듈은 연결을 새로 생성하지 않는다. 생성한 Worry와 라벨만으로는 이 경로를 실행할 수 없다.
Quote도 추출 결과에 원문 `quote`와 고유 `quote_id`를 붙여 준비해야 한다.

## 기본 점수

| 항목 | 점수 |
|---|---|
| 연결된 Worry 중 최대 원문 cosine similarity | × 0.5 |
| Query case와 Quote case cosine similarity | × 0.5 |
| Quote를 추천한 추가 Worry 수 | (투표수 - 1) × 0.05 |
| Behavior 일치 | +0.1 (최대 한 번) |
| Situation 교집합 | 라벨당 +0.1 |
| Emotion 교집합 | 라벨당 +0.1 |
| Solution 일치 | +0.1 (최대 한 번) |

원본 주석에는 0.3/0.7, Emotion 및 Solution 0.05도 적혀 있었지만 실제 계산은
위 표와 같았다. 실제 실행값을 기본값으로 사용한다. 점수는 확률이 아니며 1을 넘을 수 있다.
빈 라벨끼리는 보너스를 주지 않고, 같은 Worry의 중복 Quote ID는 한 표로 계산한다.
정렬 전 반올림하지 않으며 동점이면 문자열 quote_id 순서로 정렬한다.

## 파일과 입력

- `rerank.py`: 임베딩 검색, 후보 제한, 점수 계산, `RerankConfig`
- `case_label_rerank.py`: case cosine base 점수와 공통 라벨 가산점 계산
- `judge_quote_worry_pairs.py`: 명언별 top 10 적절성 Judge와 직접 인용 응답 생성
- `render_worry_judge_review.py`: 쌍별 Judge 결과를 Worry 중심 HTML로 재구성
- `records.py`: legacy JSON/Python list 문자열과 현재 라벨 형식 정규화
- `run_rerank.py`: CSV, JSON 배열, JSONL 파일 입출력과 로컬 모델 로드
- `tests/test_rerank.py`: 수식, 후보 제한, 누락값, 현재 스키마 호환 검증

DB Worry 필수 필드: `worry`, `safe_quote_ids` (빈 후보는 `[]`).
Quote 필수 필드: `quote_id`, `quote`, `case` 또는 `summary`.
Query 필수 필드: `worry`, `case` 또는 `summary` (중첩 `understanding.summary`도 지원).
알 수 없는 safe Quote ID, 중복 Quote ID, 빈 본문/case는 오류로 처리한다.

라벨은 선택 사항이다. Emotion/Situation은 legacy 배열, 현재 primary/secondary 객체,
중첩 `understanding`, 생성 결과의 평탄화 필드를 지원한다. 입력 `target_situation`은
검증 목표이므로 검색 라벨로 사용하지 않는다. Quote에 Emotion이 없으면 해당 보너스는 0이다.
현재 `intervention.actions[].direction`은 Behavior 집합으로 비교하며 최대 한 번 가산한다.
Action target은 legacy 점수에 없으므로 사용하지 않는다.

`실패/좌절`은 `실패/미달`로 정규화한다. Solution은 legacy끼리 비교할 때 9개 구분을
유지한다. 한쪽이 v2 support_strategy이면 migration_v2의 대응 관계에 따라 Motivation /
Hope Induction을 HOPE_MOTIVATION으로, Normative Guidance / Reality Check를
GROUNDING_GUIDANCE로 묶는 등 7개 전략으로 비교한다. legacy `direction` 열도 지원한다.

## 실행

NumPy와 기존 임베딩 라이브러리 sentence-transformers를 사용한다. CLI는 로컬에 준비된
모델 디렉터리를 요구한다. Legacy 모델은 `BAAI/bge-m3`였다. 예시 경로는 실제 준비한
파일 및 모델 경로로 지정한다. 출력은 Query별 점수 내역이 포함된 JSONL이다.

```powershell
python -X utf8 AI/retrieve/run_rerank.py `
  --worries path/to/worries_with_safe_ids.jsonl `
  --quotes path/to/labeled_quotes.jsonl `
  --queries path/to/queries.jsonl `
  --model-dir path/to/local/bge-m3 `
  --output AI/data/retrieved/worry_quote_results.jsonl
```

`--config weights.json`으로 `RerankConfig` 필드를 재정의할 수 있다.
예: `{"candidate_worries": 30, "top_k": 10, "vote_bonus": 0.02}`.
출력 파일이 존재하면 덮어쓴다. DB 임베딩은 엔진 초기화 시 한 번 계산해 메모리에 보관한다.

## Case 기반 Quote-Worry rerank

새 임베딩 실험은 `case_label_rerank.py`를 사용한다. Worry `summary`와 Quote `case`의
cosine similarity를 base 점수로 두고, Situation과 Emotion은 공통 라벨당 `+0.1`,
Behavior와 Solution은 하나 이상 일치할 때 각각 `+0.1`을 더한다. 한쪽에 없는 라벨에는
보너스를 주지 않는다. 후보 임베딩과 숫자 실험 노트북은 `AI/retrieve_emb`에 있다.

명언별 top 10을 Judge하려면 임베딩 노트북에서 grouped JSONL을 저장한 뒤 실행한다.
각 pair는 적절 여부, 판단 근거, 위험 플래그, 정확한 직접 인용, 사용자에게 건넬 응답을
생성한다. 중단된 실행은 `--resume`으로 이어간다.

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

## EmbeddingGemma final index

최종 검색 인덱스는 Judge 승인 Quote가 하나 이상인 Worry만 포함한다. 원본 Worry
12,647개 중 승인 연결이 없는 675개를 제외하고 11,972개를 사용한다. Worry 원문과
Quote case는 Android 앱과 같은 `embeddinggemma-300m-Q4_0.gguf`의 document prompt로
임베딩하며, 서비스의
입력 Worry와 입력 case는 반드시 query prompt로 임베딩해야 한다.

- query: `task: search result | query: {content}`
- document: `title: none | text: {content}`

```powershell
python -X utf8 AI/retrieve_emb/build_embeddinggemma_index.py
```

결과는 `AI/data/retrieved/worry_quote_index/embeddinggemma_android_q4_v1/`에 저장된다.
`worries.jsonl`에는 `safe_quote_ids`가 병합된 검색 DB가, `quotes.jsonl`에는 Quote
레코드가 들어 있다. `worry_embeddings.npy`와 `quote_case_embeddings.npy`의 행은
각 JSONL의 행 순서와 정확히 대응한다. 제외된 Worry는 `dropped_worries.jsonl`,
모델·프롬프트·원본 해시·벡터 차원은 `manifest.json`에서 확인한다.
`worry_embedding_index.json`과 `quote_embedding_index.json`에는 ID와 벡터 행 번호의
양방향 매핑이 들어 있다. Android 배포 파일은 이 폴더를 직접 복사하지 않고
`AI/retrieve_emb/export_android_index.py`로 생성한다.

런타임 prompt와 Ollama 호출 구현은 `embeddinggemma.py`를 공용으로 사용한다.
인덱스 생성은 배치별 상태 JSON을 기록하므로 중단 후 같은 명령으로 재개할 수 있다.
manifest의 `model_artifact.sha256`은 앱 GGUF와 동일한지 확인하는 기준이다.

## Final raw-Worry pipeline

`FinalWorryQuotePipeline`은 걱정 원문 하나를 받아 다음 과정을 한 번에 실행한다.

1. `gemma4:26b`로 summary, Emotion, Situation을 추출한다.
2. 입력 Worry와 summary를 EmbeddingGemma query prompt로 임베딩한다.
3. 저장된 Worry document 벡터에서 유사 Worry 50개를 찾는다.
4. 유사 Worry들의 Judge 승인 `safe_quote_ids`만 Quote 후보로 합친다.
5. Worry 유사도, Quote case 유사도, vote, Situation/Emotion 일치 점수로 재랭킹한다.
6. Quote top 5를 반환한다.

```python
from retrieve import FinalWorryQuotePipeline

pipeline = FinalWorryQuotePipeline()
result = pipeline.recommend("요즘 일이 자꾸 밀려서 불안해요.")
top5 = result["retrieval"]["top_matches"]
```

실행형 검토 Notebook은 `AI/retrieve/final_worry_quote_pipeline_test.ipynb`이다.
`WORRY` 변수만 바꾸고 해당 셀 아래를 다시 실행하면 추출 결과, Quote top 5,
유사 Worry 10개와 점수 구성 요소를 확인할 수 있다. Ollama에서 `gemma4:26b`와
`embeddinggemma:latest`가 실행 가능해야 한다.
