# 후속 사건과 고민 생성 실험 v2

페르소나와 그 사람이 겪은 일을 바탕으로 사건을 세 유형으로 생성합니다. 이전 경험에서 이어진 사건(`MEMORY_CONTINUATION`), 페르소나의 일상에서 생긴 사건(`PERSONA_EVENT`), 새로운 생활 사건(`NOVEL_LIFE_EVENT`)입니다. 사건 자체와 그 뒤에 생성한 고민은 각각의 v2 평가 프롬프트로 검토합니다.

기본 결과 폴더는 `AI/data/experiments/nemotron_future_event_generation_v2_15/`입니다.

```powershell
python AI/data_pipeline/future_worry/exp/future_event_generation_v2/run_future_event_generation_v2.py `
  --num-pairs 15 --temperature 0.9 --resume
```
