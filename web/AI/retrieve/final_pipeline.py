"""End-to-end raw Worry analysis and safe Quote top-5 retrieval."""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import sys
from typing import Any, Callable

import numpy as np

AI_ROOT = Path(__file__).resolve().parents[1]
PIPELINE_ROOT = AI_ROOT / "data_pipeline"
sys.path.insert(0, str(PIPELINE_ROOT))

from common.inference import create_text_generator
from common.model_registry import DEFAULT_CONFIG, load_pipeline_config, model_config
from label_extraction import LABEL_PROMPT_VERSION, extract_worry_labels
from retrieve.embeddinggemma import DOCUMENT_PREFIX, QUERY_PREFIX, ollama_embed
from retrieve.records import context, identifier, metadata, safe_ids, text
from retrieve.rerank import RerankConfig, normalized, rank_safe_candidates


DEFAULT_INDEX = AI_ROOT / "data/retrieved/worry_quote_index/embeddinggemma_android_q4_v1"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


class FinalWorryQuotePipeline:
    """Analyze one raw Worry and retrieve only previously Judge-approved Quotes."""

    def __init__(
        self,
        index_dir: Path = DEFAULT_INDEX,
        config: RerankConfig | None = None,
        *,
        label_config: Path = DEFAULT_CONFIG,
        generator: Any | None = None,
        embedder: Callable[..., np.ndarray] = ollama_embed,
        label_extractor: Callable[..., tuple[dict | None, dict]] = extract_worry_labels,
    ) -> None:
        self.index_dir = Path(index_dir)
        self.config = config or RerankConfig(candidate_worries=50, top_k=5)
        self.embedder = embedder
        self.label_extractor = label_extractor
        self._generator = generator
        self._label_config_path = Path(label_config)
        self.manifest = json.loads(
            (self.index_dir / "manifest.json").read_text(encoding="utf-8")
        )
        if self.manifest.get("query_prefix") != QUERY_PREFIX:
            raise ValueError("Index query prompt differs from runtime EmbeddingGemma prompt")
        if self.manifest.get("document_prefix") != DOCUMENT_PREFIX:
            raise ValueError("Index document prompt differs from runtime EmbeddingGemma prompt")
        self.embedding_model = str(self.manifest["model"])
        self.worries = read_jsonl(self.index_dir / "worries.jsonl")
        self.quotes = read_jsonl(self.index_dir / "quotes.jsonl")
        self.worry_vectors = np.load(
            self.index_dir / "worry_embeddings.npy", mmap_mode="r"
        )
        self.case_vectors = np.load(
            self.index_dir / "quote_case_embeddings.npy", mmap_mode="r"
        )
        if self.worry_vectors.shape != (
            len(self.worries), self.manifest["embedding_dimension"]
        ):
            raise ValueError("Worry records and embedding index differ")
        if self.case_vectors.shape != (
            len(self.quotes), self.manifest["embedding_dimension"]
        ):
            raise ValueError("Quote records and case embedding index differ")
        self.quote_ids = [identifier(row.get("quote_id")) for row in self.quotes]
        if len(set(self.quote_ids)) != len(self.quote_ids):
            raise ValueError("Quote IDs must be unique")
        self.links = [safe_ids(row) for row in self.worries]
        if any(not values for values in self.links):
            raise ValueError("Final index must not contain Worries without safe Quotes")
        unknown = set().union(*self.links) - set(self.quote_ids)
        if unknown:
            raise ValueError(f"Safe Quote IDs are missing from Quote records: {sorted(unknown)}")
        self.quote_metadata = [metadata(row) for row in self.quotes]
        self.quote_by_id = dict(zip(self.quote_ids, self.quotes))

    def _get_generator(self) -> Any:
        if self._generator is None:
            config = load_pipeline_config(self._label_config_path)
            self._generator = create_text_generator(model_config(config, "analysis"))
        return self._generator

    def analyze(self, worry: str, *, seed: int = 3407) -> tuple[dict, dict]:
        raw = text(worry)
        if not raw:
            raise ValueError("Worry input must be nonempty")
        understanding, validation = self.label_extractor(
            self._get_generator(), raw, seed=seed, max_retries=3,
        )
        if understanding is None or not validation.get("valid"):
            raise RuntimeError(
                "Worry label extraction failed: "
                + "; ".join(validation.get("errors") or ["unknown error"])
            )
        return {"worry": raw, "understanding": understanding}, validation

    def search_labeled(self, query: dict[str, Any]) -> dict[str, Any]:
        worry, case = text(query.get("worry")), context(query)
        if not worry or not case:
            raise ValueError("Labeled query requires Worry and summary/case")
        query_vectors = normalized(
            self.embedder(
                [worry, case], model=self.embedding_model, role="query"
            ),
            2,
        ).astype(np.float32)
        worry_similarities = np.clip(self.worry_vectors @ query_vectors[0], -1, 1)
        case_similarities = np.clip(self.case_vectors @ query_vectors[1], -1, 1)
        matches, candidate_count, nearest = rank_safe_candidates(
            query, self.worries, self.quotes, self.links, self.quote_ids,
            self.quote_metadata, worry_similarities, case_similarities, self.config,
        )
        for rank, match in enumerate(matches, 1):
            quote = self.quote_by_id[match["quote_id"]]
            match["rank"] = rank
            match["quote_case"] = context(quote)
            match["source_metadata"] = quote.get("source_metadata", {})
            match["source_worries"] = [
                {
                    "sample_id": str(self.worries[index]["sample_id"]),
                    "similarity": float(worry_similarities[index]),
                    "worry": self.worries[index]["worry"],
                }
                for index in match["source_worry_indices"][:5]
            ]
        similar_worries = [
            {
                "rank": rank,
                "sample_id": str(self.worries[index]["sample_id"]),
                "similarity": float(worry_similarities[index]),
                "worry": self.worries[index]["worry"],
                "safe_quote_count": len(self.links[index]),
            }
            for rank, index in enumerate(nearest, 1)
        ]
        return {
            "worry": worry,
            "case": case,
            "config": asdict(self.config),
            "embedding_model": self.embedding_model,
            "candidate_count": candidate_count,
            "similar_worries": similar_worries,
            "top_matches": matches,
        }

    def recommend(self, worry: str, *, seed: int = 3407) -> dict[str, Any]:
        query, validation = self.analyze(worry, seed=seed)
        retrieval = self.search_labeled(query)
        return {
            "input": query["worry"],
            "analysis": query["understanding"],
            "analysis_validation": validation,
            "analysis_model": str(
                getattr(self._generator, "model", "configured analysis model")
            ),
            "label_prompt_version": LABEL_PROMPT_VERSION,
            "retrieval": retrieval,
        }
