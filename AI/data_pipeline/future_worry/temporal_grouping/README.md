# 두 고민의 시간적 연속성과 맥락 평가

같은 페르소나의 두 고민에 대해 두 가지를 따로 묻습니다. 하나는 앞선 고민이 뒤의 고민으로 이어질 수 있는지이고, 다른 하나는 두 맥락을 한 상황에 함께 담을 수 있는지입니다.

| 단계 | 코드 |
| --- | --- |
| 페르소나 10명에 상황 13개씩 배정 | `run_nemotron_fixed_persona_situations.py` |
| 임베딩, 후보 쌍 구성, 평가 결과를 그래프로 묶기 | `run_temporal_similarity_grouping.py` |
| 두 평가 함께 실행 | `run_dual_axis_analysis.py` |
| 한 기준만 평가 | `run_temporal_continuity.py`, `run_context_composability.py` |

## 두 기준으로 평가하기

```bash
python AI/data_pipeline/future_worry/temporal_grouping/run_dual_axis_analysis.py \
  --input AI/data/experiments/nemotron_fixed_persona_10_situation13_s3407/all_results.jsonl \
  --output-dir AI/data/experiments/nemotron_dual_axis_pilot_10 \
  --num-personas 10 --top-k 12 \
  --embedding-backend ollama --embedding-model qwen3-embedding:8b \
  --judge-model gemma4:26b --judge-confidence-min 0.0 --resume
```

두 평가는 임베딩 캐시와 `pairwise_similarity.jsonl`을 공유하되, 상대 평가 결과를 프롬프트에 넣지 않습니다. 판정은 각각 `temporal_*`, `composition_*`에 저장하고, `joint_pair_analysis.jsonl`에서 같은 고민 쌍의 결과를 비교합니다. 두 맥락으로 새 고민을 만드는 과정은 [맥락 조합 실험](../context_composition_generation/README.md)에 있습니다.
