# Future worry experiments

현재 권장 실행 버전이 아닌 이전 세대 및 calibration 코드다.

- `trigger_centric_generation/`: trigger 중심 v1
- `future_event_generation_v2/`, `v3/`: v4 이전 생성기와 v4 내부 의존 코드
- `future_worry_rejudge_v5/`, `v5_1/`: v5.2 이전 Judge
- `future_worry_v5_1_calibration/`: trigger leakage와 emergence 보정·비교 실험

재현성과 최신 코드의 내부 의존성 때문에 보존한다. 새 실험의 기본 진입점은 상위
디렉터리의 `future_event_generation_v4/`와 `future_worry_rejudge_v5_2/`다.
