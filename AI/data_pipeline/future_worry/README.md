# 같은 사람의 고민이 시간에 따라 달라지는 과정

한 페르소나가 털어놓은 여러 고민 중에서 시간적으로 이어지는 쌍을 찾습니다. 두 고민의 맥락을 함께 설명할 수 있는 사건을 만든 뒤, 그 사건을 겪은 사람이 새로 털어놓을 만한 고민을 생성하고 평가합니다. 결과는 `AI/data/experiments/`에 저장합니다.

## 실험 순서

1. `temporal_grouping/`에서 고민을 임베딩하고, 두 고민이 시간적으로 이어지는지와 맥락을 조합할 수 있는지를 따로 평가합니다.
2. `context_composition_generation/`에서 두 맥락을 반영한 새 고민을 실제로 생성해 조합이 자연스러운지 확인합니다.
3. `future_event_generation_v4/`에서 이전 경험을 잇는 사건(`MEMORY_CONTINUATION`)이나 페르소나의 생활에서 생길 만한 사건(`PERSONA_EVENT`)을 만들고, 그 이후의 고민을 생성합니다.
4. `future_worry_rejudge_v5_2/`에서 새 고민이 이전 내용을 되풀이하는지, 인물과 상황에 근거한 새로운 변화가 있는지 평가합니다.

## 실행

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

이전 버전과 평가 기준을 보정한 과정은 [실험 이력](exp/README.md)에 정리했습니다. v4 생성기도 v2 모듈 일부를 불러옵니다.
