# A/B/C retrieval architecture evaluation

This experiment evaluates retrieval, not the final generated comfort response.
It leaves production indexes, ranking weights and existing experiments unchanged.

## Frozen comparison

- A: raw worry query embedding against raw quote document embedding, cosine ranking.
- B: A's cosine plus the existing metadata label bonuses, over all 262 quotes.
- C: production top-50 Worry safe-link union and production reranking.
- All arms use the same EmbeddingGemma Android Q4 model and 262-quote catalog.
- The 100 cached queries are from distinct personas. The C search excludes all
  worries with the same persona and any exactly identical worry text.
- Query labels and summaries are frozen, not regenerated. Raw quote embeddings
  are newly generated. A two-query probe must match the cached model vectors with
  cosine above 0.999 before the caches can be combined.
- The 100 C top-10 lists were verified to match the previous frozen production
  candidate results exactly.

This is a controlled comparison of current architectures, not an exact replay of
the historical BGE-M3 rich-text retrieval system. C-B also changes votes and case
scores, so it does not isolate the Worry layer as a single causal factor.

## Full-catalog relevance evaluation

The `full13` scope takes the first query in each of the 13 situation strata of the
frozen 100-query sample, without using new relevance results for selection.
All 262 quotes are assessed for every selected query: 3,406 relevance judgments.
The quote catalog is separately classified as metaphorical, abstract or literal.

Gemma4 31B evaluates raw worry and quote text only. It never receives method names,
rankings, retrieval scores, metadata labels, or existing safe-link approvals.
Catalog order is deterministically shuffled. Batches contain at most 32 quotes.
Output arrays map positionally to the saved input order, and their length, type
and grade bounds are validated. All prompts, inputs and raw responses are saved.
Settings: temperature 0, seed 3407, context 8192, maximum output 1024, thinking off.

Grades: 0 unrelated/inappropriate, 1 generic or weak help, 2 appropriate,
3 strongly appropriate. Grades >= 2 are relevant. Metaphor classification is a
property of the quote, and is intersected with relevance for each query.

A first verbose pilot is preserved in `pilot_verbose`; it is not combined with
the compact-output main evaluation in `full13`.

## Metrics

- NDCG@5 uses gain `2**grade - 1`. The ideal ranking is calculated from the entire
  judged catalog for that query, not merely the retrieved items.
- Recall@10 is the number of relevant top-10 quotes divided by all relevant
  quotes in the catalog.
- Metaphorical Recall@10 uses the relevant metaphorical subset as denominator.
  A separate metaphorical-or-abstract Recall@10 covers the broader definition.
- Queries with zero relevant items for a metric are excluded from that metric's
  mean and the valid query count is reported. They are not counted as zero recall.
- Diversity at 5 and 10 is reported on all 100 queries as catalog coverage,
  maximum per-quote query exposure, exposure entropy, mean within-list case-vector
  cosine distance, and the mean number of distinct situation labels.
- B-A, C-B and C-A differences use query-paired bootstrap intervals (10,000 draws)
  and exploratory two-sided sign-flip p-values (20,000 draws). No multiple-testing
  correction is applied to exploratory contrasts; the three primary C-B tests
  (NDCG, Recall, metaphorical Recall) additionally receive Holm correction.
  Positive point estimates alone do not prove improvement.

## Run and resume

Run from the repository root with the local Ollama server available:

```powershell
python -X utf8 AI/retrieve_ML/compare_retrieval_architectures.py prepare
python -X utf8 AI/retrieve_ML/compare_retrieval_architectures.py judge --scope full13 --execute
python -X utf8 AI/retrieve_ML/compare_retrieval_architectures.py report --scope full13
```

The Judge command skips successfully completed calls and checks stored model
identity and configuration. `--max-calls 1` is useful for a timing pilot. Without
`--execute`, it only prepares evaluation jobs. `render` updates the progress HTML
without publishing incomplete quality metrics. Errors preserve the raw response
and stop execution; missing judgments are never treated as negative labels.

Output directory: `AI/retrieve_ML/results/architecture_abc_20261025/`.
HTML report: `AI/docs/retrieval_architecture_abc_report.html`.
`full13/human_review_blind.csv` contains shuffled top-10 unions without method
names or Judge grades. It is a review aid, not evidence of completed human review
and not enough by itself to establish human full-catalog recall.

## Interpretation boundaries

The queries are synthetic and were selected from an index with approved links.
Only one query per situation is fully evaluated, limiting statistical power and
within-situation coverage. The Judge belongs to the same model family used in
earlier data construction, so independent human calibration remains necessary.
The full-catalog denominators are LLM judgments, not a human gold standard.
This experiment measures neither actual user satisfaction nor production latency.

## Same-100-query extension

`full100` uses the exact 100 query IDs and order from `rankings.json`. All three
requested measures (Recall@10, NDCG@5, unique recommended quote counts at 5 and 10)
therefore refer to the same query set. There are 26,200 query-quote relevance pairs.

The 126 completed `full13` calls (117 relevance batches and 9 metaphor batches)
are reused only after comparing the rubric, model identity, input hashes, batch
size and each batch's full input contents/order. Their source hashes are stored
in `full100/reused_calls.json`. The remaining 87 queries require 783 new calls
and 22,794 relevance judgments. Additional catalog order uses shuffle seed
1003407; inference seed stays 3407. These choices are fixed before looking at
the additional judgments. Previously judged queries are not rebatched.

```powershell
python -X utf8 AI/retrieve_ML/compare_retrieval_architectures.py judge --scope full100 --execute
python -X utf8 AI/retrieve_ML/compare_retrieval_architectures.py report --scope full100
```

The separate report `AI/docs/retrieval_architecture_abc_100_report.html` is
refreshed every 10 completed calls; while incomplete, the browser reloads it
every 30 seconds. The original 13-query report is preserved. No partial quality
averages are published while the full-catalog run is incomplete. Existing human
annotations are not overwritten when the report is refreshed.
