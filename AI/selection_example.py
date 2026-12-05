"""Trace a synthetic recommendation using the project's ranking and selection code."""
import numpy as np

from generate_final_answer.run_comparison import validate
from retrieve.records import metadata
from retrieve.rerank import RerankConfig, rank_safe_candidates


def main():
    worry = {"worry": "새로운 일을 시작하려니 망설여져요."}
    quotes = [
        {"quote_id": "step", "quote": "작은 한 걸음도 시작이다."},
        {"quote_id": "pause", "quote": "숨을 고르는 시간도 내 시간이다."},
        {"quote_id": "speed", "quote": "속도를 높여 보자."},
    ]
    # Fixed cosine scores make this example runnable without an embedding model.
    # Even a high case score cannot admit a quote without an approved link.
    candidates, _, _ = rank_safe_candidates(
        worry, [worry], quotes, [["step", "pause"]],
        [quote["quote_id"] for quote in quotes], [metadata(quote) for quote in quotes],
        np.array([0.9]), np.array([0.8, 0.6, 1.0]), RerankConfig(),
    )
    for rank, candidate in enumerate(candidates, 1):
        print(f"검색 {rank}위  {candidate['quote_id']}  {candidate['final_score']:.2f}")

    # Replay a synthetic model response through the same validator as the experiment.
    response = {"selected_quotes": [{"quote_index": 1, "rank": 1}],
                "comfort": "지금은 숨을 고르고 천천히 시작해도 괜찮아요."}
    result = validate(response, candidates)
    first = result["selected_quotes"][0]
    print(f"최종 1위  {first['quote_id']}  {first['quote']}")
    print(result["comfort"])


if __name__ == "__main__":
    main()
