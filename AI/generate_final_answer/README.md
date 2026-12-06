# 후보 순위가 최종 위로 응답에 미치는 영향

같은 고민이라도 상위에 어떤 명언을 놓느냐에 따라 최종 문장이 달라질 수 있습니다. 기존 점수식, 교차 특성 선형 모델, LambdaMART가 각각 고른 명언 5개를 같은 생성 모델에 주고 결과를 비교했습니다. 고민 30개에서 얻은 위로 응답 90개를 사람이 검토한 결과, 학습 모델로 바꿀 만한 이점이 뚜렷하지 않아 기존 점수식을 유지했습니다.

각 방식이 평가용 폴드에서 고른 후보 5개를 같은 생성 프롬프트에 넣었습니다. Python 표준 라이브러리와 로컬 Ollama를 사용하며, 기본 생성 모델은 `gemma4:31b`입니다. `--model`로 다른 모델을 지정할 수 있습니다.

## 후보로 위로 응답 생성하기

아래 명령은 저장소 루트에서 고민 10개에 세 가지 후보 목록을 적용해 생성 입력 30건을 준비합니다. 모델은 `--execute`를 붙였을 때 호출합니다.

```powershell
python -X utf8 AI/generate_final_answer/run_comparison.py --count 10 --output AI/generate_final_answer/results/comparison_10
```

같은 명령에 `--execute`를 붙이면 생성합니다. 중단 후 같은 명령을 실행하면 성공한 호출은 건너뜁니다. 실패한 호출만 재시도하려면 `--retry-errors`도 붙입니다.

```powershell
python -X utf8 AI/generate_final_answer/run_comparison.py --count 10 --output AI/generate_final_answer/results/comparison_10 --execute
```

`--count 30`은 기존 검토 30개 전체, `--offset 20 --count 10`은 추가 검토했던 10개입니다. 범위·프롬프트·모델·생성 설정을 바꾸면 새 출력 디렉터리를 사용해야 합니다. 기본 temperature=0, seed=3407, think=false, context=8192, 최대 생성=2048토큰입니다. 기본 호출 제한 시간은 300초이며 `--timeout`으로 변경합니다.

## 저장 결과

- `comparison.html`: 고민별 세 방식의 최종 1위, 위로 응답, 선택·제외 명언 비교. 모델 이름이 공개된 화면입니다.
- `jobs.json`, `prompt.txt`, `manifest.json`: 입력 후보·완성 프롬프트·원본 프롬프트·해시·실행 설정.
- `calls/*.json`: 호출별 원문 응답·검증 결과·시간·오류. 재시도 시 이전 실패 기록도 보존합니다.
- `results.json`, `summary.json`: 결과 전체와 방식별 성공/실패/대기 수. 품질 점수는 아닙니다.
- `model.json`: 실제 Ollama 모델 정보. 재개 시 모델 digest 변경을 차단합니다.

## 재현 범위와 해석

원본 `prompt.md`의 `$input`을 `{"worry": "고민 원문", "quotes": ["명언 텍스트", ...]}`로, `${quotes.lastIndex}`를 마지막 인덱스로 치환합니다. 후보 순서를 유지하고 모델명·점수·사람 평가·Judge 판정을 LLM 입력에 넣지 않습니다. 템플릿 자체는 변경하지 않습니다.

프롬프트 안에서 후보 선택·제외, 재정렬, 최종 1위 기반 응답 생성을 한 번에 수행합니다. 별도 Judge로 최종 응답을 다시 평가하는 단계는 추가하지 않았습니다. 최소 한 개 선택 조건 때문에 전부 제외할 수 없습니다.

코드는 선택 개수, 인덱스 범위·중복, 연속 순위, 비어 있지 않은 comfort, 잘린 출력 여부를 검증합니다. 의미 적합성, 문장 수, rank 1만 활용했는지, 억지 해석·정서적 압박 여부는 별도 검토가 필요합니다. 오류를 휴리스틱이나 다른 후보로 자동 대체하지 않습니다.

```powershell
python -m unittest discover -s AI/generate_final_answer -p "test_*.py"
```

## 고민 30개에서 생성한 응답 90개를 사람이 평가하기

```powershell
python -X utf8 AI/generate_final_answer/run_comparison.py --count 30 --output AI/generate_final_answer/results/comparison_30 --execute
python -X utf8 AI/generate_final_answer/render_blind_review.py --source AI/generate_final_answer/results/comparison_30
```

90개 생성이 모두 성공해야 `blind_review.html`을 생성합니다. 고민마다 A/B/C를 무작위 배치하며 최종 1위 명언과 위로만 표시합니다. 모델명·후보 순위는 표시하지 않습니다. 로컬 HTML의 소스를 살펴보면 매핑을 확인할 수 있으므로 검토 중에는 소스와 `comparison.html`, `blind_manifest.json`을 열지 않습니다.

건넬 만함 / 무난하지만 아쉬움 / 부적절 / 판단 보류를 선택합니다. 문제 유형과 메모는 선택 사항입니다. 90개 응답 모두 보류 없이 평가하면 모델별 결과 공개 버튼이 활성화됩니다. 브라우저 저장과 JSON 내보내기·불러오기를 지원하며, 결과 공개 후 변경은 기록에 표시합니다. 내보낸 파일은 `final_response_human_review_30.json`입니다. 원래 30개 고민을 본 동일 검토자의 반복 평가이고 앞선 1개 생성 결과도 공개했으므로 독립적인 완전 블라인드 테스트로 해석하지 않습니다.

```powershell
node AI/generate_final_answer/test_blind_review.cjs AI/generate_final_answer/results/comparison_30/blind_review.html
```

## 평가 모델로 위로 응답 검토하기

`run_judge.py`는 생성이 끝난 `run_comparison.py`의 `results.json`을 평가합니다.
평가 대상은 선택한 명언을 바탕으로 작성한 **최종 위로 문장**입니다.
Python 표준 라이브러리와 Ollama만 필요합니다. 기존 생성 결과는 변경하지 않습니다.

- `judge_prompt.md`: 공통 평가 지시. `$rubric`, `$input`, `$schema`를 각각 정확히 한 번 유지합니다.
- `judge_rubric.json`: 축 ID·이름·설명·1~5점별 기준. 축 추가·삭제도 가능하며 코드 수정은 필요 없습니다. `version`도 함께 갱신하세요.
- 기본 5개 축: 맥락 충실성, 공감, 명언 활용, 정서적 안전, 전달력. 초안 기준이므로 사람 평가와 대조하며 조정하세요.
- 축마다 `score`, `reason`, `evidence`를 저장합니다. 점수는 1~5 정수(높을수록 좋음), 판단 불가는 null입니다. 인용 근거는 입력에 실제 존재하는지 검사합니다.
- 최종 판정은 `deliverable / acceptable / inappropriate / abstain`입니다. 자동 가중합이나 DPO 선호쌍은 만들지 않습니다.

다음 예시는 위로 응답 3건의 평가 입력을 준비합니다. `--count`는 고민 수가 아니며, 생략하면 성공한 생성 응답 전체를 사용합니다. 기본 source에는 30개 고민 × 3방식 = 90개 응답이 있습니다.

```powershell
python -X utf8 AI/generate_final_answer/run_judge.py --count 3 --output AI/generate_final_answer/results/judge_axes_pilot_v1
```

`jobs.json`에서 완성 프롬프트를 확인한 뒤 같은 명령에 `--execute`를 붙이면 실제 평가합니다. 기본 모델은 `gemma4:31b`이며 설치된 다른 모델은 `--model`로 지정합니다.

```powershell
python -X utf8 AI/generate_final_answer/run_judge.py --count 3 --output AI/generate_final_answer/results/judge_axes_pilot_v1 --execute
```

전체 평가 또는 다른 프롬프트 실험은 새 출력 폴더를 사용합니다.

```powershell
python -X utf8 AI/generate_final_answer/run_judge.py --source AI/generate_final_answer/results/comparison_30/results.json --prompt AI/generate_final_answer/judge_prompt.md --rubric AI/generate_final_answer/judge_rubric.json --output AI/generate_final_answer/results/judge_axes_full_v1 --execute
```

같은 명령을 재실행하면 완료된 호출은 건너뜁니다. 실패한 호출 재시도는 `--retry-errors`를 추가합니다. 이전 실패 원문은 보존됩니다. 모델·프롬프트·축·입력·샘플 범위·생성 설정이 바뀌면 같은 폴더로 재개할 수 없습니다. 모델 digest 변경도 차단합니다.

저장 결과:

- `manifest.json`, `model.json`: 입력 해시·설정 및 실제 실행한 모델 정보.
- `prompt.txt`, `rubric.json`, `jobs.json`: 평가 기준과 실제 입력 스냅샷.
- `calls/*.json`: 호출별 원문, 판정, 시간, 실패와 재시도 기록.
- `results.json`: 고민·후보·위로와 판정을 합친 상세 결과.
- `scores.csv`: 응답별 각 축 점수·이유·인용 근거. UTF-8 BOM으로 저장합니다.
- `summary.json`: 전체 및 방법별 점수 평균·분포·유효 표본 수·보류 수·판정 빈도.

생성 실패 응답은 평가 대상에서 제외하고 manifest에 개수를 기록합니다. Judge 실패와 판단 보류는 0점으로 넣지 않습니다. 모델명·검색 점수·사람 판정은 Judge 입력에서 제외합니다. 실행 중 결과가 매 호출마다 갱신됩니다. JSON 형식이나 인용 검증 통과는 의미적 평가의 정확성을 보장하지 않습니다. 같은 고민의 여러 응답은 독립 표본이 아니므로 방법 간 평균 차이를 통계적 우월성으로 해석하지 마세요.

기본 설정에서는 응답을 생성하는 모델과 평가하는 모델이 같은 계열입니다. 독립 Judge 및 새 고민의 사람 평가로 기준을 보정한 뒤 학습 신호로 사용하세요. 기존 생성 프롬프트의 '최소 1개 선택' 규칙은 유지하며, 전부 제외 응답의 평가는 현재 입력 스키마에서 지원하지 않습니다.
