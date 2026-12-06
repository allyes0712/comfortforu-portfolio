# Nemotron 페르소나로 고민 만들기

페르소나와 상황을 조합해 합성 고민을 만드는 초기 실험입니다. 작은 표본에서 생성 결과를 확인한 뒤, 연령대와 상황별로 표본을 고르게 배정했습니다.

| 파일 | 역할 |
| --- | --- |
| `run_nemotron_pilot.py` | 소수의 페르소나로 생성 과정 점검 |
| `run_nemotron_situation_65.py` | 상황 13개에서 5건씩 총 65건 생성 |
| `run_nemotron_balanced_generation.py` | 연령대와 상황별 표본 수를 맞춘 데이터 생성 |
| `render_nemotron_balanced_review.py` | 생성된 고민을 브라우저에서 검토할 HTML로 변환 |

페르소나마다 상황 13개를 모두 배정하는 방식은 [고민 생성 안내](../README.md)를 참고하세요.
