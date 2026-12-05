import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve.final_pipeline import FinalWorryQuotePipeline
from retrieve.rerank import RerankConfig


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def test_raw_worry_runs_analysis_embedding_and_safe_rerank(tmp_path):
    worries = [
        {"sample_id": "w1", "worry": "시험이 불안해요", "safe_quote_ids": ["q1"]},
        {"sample_id": "w2", "worry": "관계가 힘들어요", "safe_quote_ids": ["q2"]},
    ]
    quotes = [
        {"quote_id": "q1", "quote": "다시 시작할 수 있다", "case": "실패 후 불안", "situation": ["실패/미달"]},
        {"quote_id": "q2", "quote": "함께 걸어가라", "case": "관계 갈등", "situation": ["대인관계"]},
    ]
    write_jsonl(tmp_path / "worries.jsonl", worries)
    write_jsonl(tmp_path / "quotes.jsonl", quotes)
    np.save(tmp_path / "worry_embeddings.npy", np.asarray([[1, 0], [0, 1]], dtype=np.float32))
    np.save(tmp_path / "quote_case_embeddings.npy", np.asarray([[1, 0], [0, 1]], dtype=np.float32))
    (tmp_path / "manifest.json").write_text(json.dumps({
        "model": "fake", "embedding_dimension": 2,
        "query_prefix": "task: search result | query: ",
        "document_prefix": "title: none | text: ",
    }), encoding="utf-8")

    def extractor(generator, worry, *, seed, max_retries):
        return {
            "summary": "실패 후 불안", "emotion": {"primary": "불안", "secondary": None},
            "situation": {"primary": "실패/미달", "secondary": None},
        }, {"valid": True, "attempts": 3}

    def embedder(texts, *, model, role):
        assert role == "query" and model == "fake"
        return np.asarray([[1, 0], [1, 0]], dtype=np.float32)

    pipeline = FinalWorryQuotePipeline(
        tmp_path, RerankConfig(candidate_worries=1, top_k=1),
        generator=object(), embedder=embedder, label_extractor=extractor,
    )
    result = pipeline.recommend("시험 결과가 걱정돼요")
    assert result["analysis"]["summary"] == "실패 후 불안"
    assert result["retrieval"]["candidate_count"] == 1
    assert result["retrieval"]["top_matches"][0]["quote_id"] == "q1"
    assert result["retrieval"]["similar_worries"][0]["sample_id"] == "w1"
