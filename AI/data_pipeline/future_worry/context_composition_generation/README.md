# 두 고민의 맥락을 조합하는 실험

같은 사람이 쓴 두 고민(A, B)을 바탕으로 새로운 사건과 그 이후의 고민(C)을 만듭니다. C를 읽고 두 원문의 맥락이 자연스럽게 이어지는지, 원문 표현을 그대로 반복하지는 않았는지 평가합니다.

| 실험 | 방법 |
| --- | --- |
| 15쌍 파일럿 | `run_composition_generation_pilot.py`가 사람이 검토한 고민 쌍에서 후보를 생성합니다. 생성 지침은 `context_worry_generator.md`, 평가 지침은 `context_judge_prompt.md`에 있습니다. |
| 입력 표현 비교 | `run_context_generation_ablation.py`가 원문만 쓸 때, 원문에 상황 라벨을 더할 때, 맥락을 추상화할 때를 비교합니다. `ablation_generator_prompt.md`와 `ablation_quality_judge_prompt.md`를 사용합니다. |

## 파일럿 실행

```bash
python AI/data_pipeline/future_worry/context_composition_generation/run_composition_generation_pilot.py \
  --source-dir AI/data/experiments/nemotron_dual_axis_pilot_10 \
  --output-dir AI/data/experiments/nemotron_composition_generation_pilot_15 \
  --num-pairs 15 --candidates-per-pair 3 --temperature 0.9 \
  --generation-model gemma4:26b --judge-model gemma4:26b --resume
```

이 실험은 시간적 연속성 평가에서 저장한 판정과 캐시를 입력으로 읽습니다.
