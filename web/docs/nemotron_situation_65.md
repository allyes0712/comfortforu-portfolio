# Nemotron Situation-conditioned 65

- source: `nvidia/Nemotron-Personas-Korea`
- contract: 13개 schema v2 SITUATION × 서로 다른 persona 5명 = 65건
- generation: `gemma4:26b`
- independent analysis: `gemma4:26b` v2 Understanding
- valid Understanding: 65 / 65
- target primary match: 55 / 65 (84.6%)
- target primary/secondary inclusive match: 59 / 65 (90.8%)
- unique worries: 65 / 65
- char-trigram cosine >= 0.72 pairs: 0

## Situation별 결과

| target | 생성 | primary 일치 | secondary 포함 일치 | 예측 primary 분포 |
|---|---:|---:|---:|---|
| 실패/미달 | 5 | 3 | 4 | 과업/성취 2, 실패/미달 3 |
| 연애/사랑 | 5 | 3 | 3 | 가족 2, 연애/사랑 3 |
| 가족 | 5 | 5 | 5 | 가족 5 |
| 친구/지인 | 5 | 5 | 5 | 친구/지인 5 |
| 사회/세상 | 5 | 4 | 5 | 과업/성취 1, 사회/세상 4 |
| 돈/경제 | 5 | 5 | 5 | 돈/경제 5 |
| 건강/신체 | 5 | 5 | 5 | 건강/신체 5 |
| 도전/변화 | 5 | 4 | 4 | 도전/변화 4, 사회/세상 1 |
| 상실 | 5 | 4 | 4 | 가족 1, 상실 4 |
| 시간/나이 | 5 | 3 | 5 | 과업/성취 2, 시간/나이 3 |
| 자아 | 5 | 5 | 5 | 자아 5 |
| 과업/성취 | 5 | 4 | 4 | 건강/신체 1, 과업/성취 4 |
| 슬럼프/번아웃 | 5 | 5 | 5 | 슬럼프/번아웃 5 |

## 검토 파일

- `worries.html`: 검색·목표 라벨·일치 여부 필터가 있는 자체 포함 뷰어
- `review.csv`: 사람 검토 및 quality_note 기입용
- `generated_worries.jsonl`: 생성 원문
- `labeled_understanding.jsonl`: 독립 v2 분석 결과
- `statistics.json`: 전체 통계

자동 일치는 생성 품질의 보조 지표다. 인접 라벨(예: 실패/미달↔과업/성취, 도전/변화↔자아)은 사람이 원문을 함께 확인해야 한다.
