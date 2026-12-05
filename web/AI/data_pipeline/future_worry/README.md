# Future worry

동일 Persona의 과거 Worry context를 파악하고, 시간적으로 이어질 수 있는 trigger와
future/current Worry를 생성·검증하는 코드 모음이다. 결과 데이터는 코드 폴더가 아닌
`AI/data/experiments/`에 저장한다.

## 권장 흐름

```text
atomic Worry panel
  -> temporal_grouping
     유사도 계산, temporal continuity와 context composability 후보 구성
  -> context_composition_generation
     Context A/B가 함께 반영되는 Worry 생성 가능성 검증
  -> future_event_generation_v4
     MEMORY_CONTINUATION 또는 PERSONA_EVENT trigger 생성
     trigger 이후 future/current Worry 생성 및 품질 판정
  -> future_worry_rejudge_v5_2
     emergence, recap, persona/context grounding 최종 재판정
```

## 디렉터리

- `temporal_grouping/`: Persona별 Worry embedding, temporal/context pair Judge와 graph grouping
- `context_composition_generation/`: Context A/B 이해 및 조합 Worry 생성 실험
- `future_event_generation_v4/`: 현재 권장 future trigger/Worry 생성기
- `future_worry_rejudge_v5_2/`: 현재 권장 future Worry Judge
- `exp/`: v1~v3 생성기, v5~v5.1 Judge, calibration 코드

## 주요 실행

```powershell
# 1. Temporal/context pair 구성
python -X utf8 AI/data_pipeline/future_worry/temporal_grouping/run_dual_axis_analysis.py --resume

# 2. Context 조합 생성 검증
python -X utf8 AI/data_pipeline/future_worry/context_composition_generation/run_composition_generation_pilot.py --resume

# 3. Future event와 Worry 생성
python -X utf8 AI/data_pipeline/future_worry/future_event_generation_v4/run_future_event_generation_v4.py --resume

# 4. 최신 v5.2 Judge
python -X utf8 AI/data_pipeline/future_worry/future_worry_rejudge_v5_2/run_future_worry_rejudge_v5_2.py `
  --input AI/data/experiments/nemotron_future_event_generation_v4_15/final_samples.jsonl `
  --output AI/data/experiments/future_worry_rejudged_v5_2.jsonl
```

v4는 이전 실험 결과를 비교·보정하는 구조라 `exp/future_event_generation_v2` 모듈을
일부 재사용한다. 따라서 `exp/`는 단순 폐기 폴더가 아니라 재현 가능한 내부
의존성도 포함한다.
