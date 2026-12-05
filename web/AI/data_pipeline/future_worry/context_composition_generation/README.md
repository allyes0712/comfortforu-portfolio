# Context Composition generation experiments

Atomic worry pair의 composability를 생성 전에 예측하지 않고, 실제 A/B 기반
CURRENT WORRY C를 생성한 후 품질과 pair realizability를 평가하는 실험이다.

- `plan.md`: generate-and-filter 개편 계획
- `context_worry_generator.md`: A/B에서 trigger와 현재 고민 C를 생성하는 prompt
- `context_judge_prompt.md`: 실제 A/B/trigger/C를 평가하는 Generated-C Judge prompt
- `run_composition_generation_pilot.py`: annotation 기반 15 pair 생성 파일럿 runner
- `run_context_generation_ablation.py`: RAW / RAW+Situation / Latent 3조건 source-echo ablation
- `ablation_generator_prompt.md`: condition 및 trigger-family 공통 generator prompt
- `ablation_quality_judge_prompt.md`: source echo를 분리 판정하는 Generated-C Judge

## Pilot 실행

```bash
python AI/data_pipeline/future_worry/context_composition_generation/run_composition_generation_pilot.py \
  --source-dir AI/data/experiments/nemotron_dual_axis_pilot_10 \
  --output-dir AI/data/experiments/nemotron_composition_generation_pilot_15 \
  --num-pairs 15 --candidates-per-pair 3 --temperature 0.9 \
  --generation-model gemma4:26b --judge-model gemma4:26b --resume
```

Temporal judge/cache는 입력 분석 정보로만 사용하며 이 runner가 변경하지 않는다.
