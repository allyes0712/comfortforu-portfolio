# Temporal grouping experiments

- `run_nemotron_fixed_persona_situations.py`: 고정 persona 10명 × 13 Situation corpus 준비
- `run_dual_axis_analysis.py`: dual-axis pilot canonical CLI
- `run_temporal_continuity.py`: Temporal Continuity branch 전용 CLI
- `run_context_composability.py`: Context Composability branch 전용 CLI
- `run_temporal_similarity_grouping.py`: embedding 공통 단계와 두 judge/graph 구현; 기존 CLI 호환 진입점
- `temporal_judge_prompt.md`: pair judge production prompt
- `temporal_judge_plan.md`: calibration 및 temporal grouping 실험 설계
- `plan.md`: Temporal Continuity × Context Composability 통합 실험 계획
- `analyze_dual_axis_annotations.ipynb`: 업로드한 human annotation과 두 Judge의 agreement/correlation 분석

새 generate-and-filter Composition 실험은 인접한
`context_composition_generation/` 디렉터리로 분리했다.

## Dual-axis pilot

두 judge를 한 번에 실행한다.

```bash
python AI/data_pipeline/future_worry/temporal_grouping/run_dual_axis_analysis.py \
  --input AI/data/experiments/nemotron_fixed_persona_10_situation13_s3407/all_results.jsonl \
  --output-dir AI/data/experiments/nemotron_dual_axis_pilot_10 \
  --num-personas 10 --top-k 12 \
  --embedding-backend ollama --embedding-model qwen3-embedding:8b \
  --judge-model gemma4:26b --judge-confidence-min 0.0 --resume
```

공유 산출물은 `pairwise_similarity.jsonl`과 embedding cache이고, judge 이후 결과는
`temporal_*`과 `composition_*` 파일로 분리된다. `joint_pair_analysis.jsonl`은 분석용
join이며 어느 한 축의 판정도 다른 축의 prompt 입력으로 사용하지 않는다.
