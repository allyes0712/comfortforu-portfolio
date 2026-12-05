# Future Event Generation v2

Persona와 accumulated memory에서 `MEMORY_CONTINUATION`, `PERSONA_EVENT`,
`NOVEL_LIFE_EVENT`를 생성하고 Trigger Judge v2와 Future Worry Judge v2로 평가한다.

기본 output은 기존 v1과 분리된
`AI/data/experiments/nemotron_future_event_generation_v2_15/`이다.

```powershell
python AI/data_pipeline/future_worry/exp/future_event_generation_v2/run_future_event_generation_v2.py `
  --num-pairs 15 --temperature 0.9 --resume
```
