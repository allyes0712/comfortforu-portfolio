#!/usr/bin/env python3
"""Worry-only similarity, LLM graph judging, grouping, and review dashboard.

Taxonomy fields are retained solely for human review and are never passed to
the embedder or edge/coherence prompts.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
import os
import random
import statistics
import sys
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

PIPELINE_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = PIPELINE_ROOT.parent
sys.path.insert(0, str(PIPELINE_ROOT))

from common.hf_inference import extract_json_object
from common.ollama_inference import OllamaTextGenerator

DEFAULT_INPUT = AI_ROOT / "data/experiments/nemotron_fixed_persona_10_situation13_s3407/all_results.jsonl"
DEFAULT_OUTPUT = AI_ROOT / "data/experiments/nemotron_dual_axis_pilot_10"
TEMPORAL_RELATIONS = {"SAME_STATE", "PROGRESSION", "CAUSAL", "SHARED_CONTEXT", "NONE"}
DIRECTIONS = {"A_TO_B", "B_TO_A", "EITHER", "NONE"}
BRIDGE_REQUIREMENTS = {"NONE", "LOW", "HIGH"}
TEMPORAL_STRONG_RELATIONS = {"SAME_STATE", "PROGRESSION", "CAUSAL"}
INTERACTION_TYPES = {"SHARED_ENTITY", "SHARED_ACTIVITY", "SHARED_RELATION", "GOAL_CONFLICT", "RESOURCE_CONFLICT", "ROLE_CONFLICT", "CAUSAL_INTERACTION", "REINFORCING_PRESSURE", "IDENTITY_CONFLICT", "OTHER", "NONE"}
REDUNDANCY_LEVELS = {"LOW", "MEDIUM", "HIGH"}
TEMPORAL_SCHEMA_VERSION = "temporal_continuity_v3"
COMPOSITION_SCHEMA_VERSION = "context_composability_v3_generation_quality"
COMPOSITION_QUALITY_DIMENSIONS = ("emergence", "both_needed", "non_recap", "groundedness", "trigger_centrality", "naturalness")
TAXONOMY_KEYS = {
    "target_situation", "target_situation_definition", "predicted_situation_primary",
    "predicted_situation_secondary", "emotion_primary", "emotion_secondary",
}


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Evaluate Temporal Continuity and Context Composability as independent axes")
    p.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    p.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    p.add_argument("--num-personas", type=int, default=10)
    p.add_argument("--top-k", type=int, default=4)
    p.add_argument("--min-similarity", type=float)
    p.add_argument("--judge-confidence-min", type=float, default=0.65)
    p.add_argument("--embedding-model", default="qwen3-embedding:8b")
    p.add_argument("--embedding-backend", choices=("sentence-transformers", "ollama"), default="sentence-transformers")
    p.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    p.add_argument("--judge-model", default="gemma4:26b")
    p.add_argument("--axis", choices=("temporal", "composition", "both"), default="both")
    p.add_argument("--annotation-per-bin", type=int, default=8)
    p.add_argument("--annotation-seed", type=int, default=3407)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--skip-llm-judge", action="store_true", help="Generate similarity/candidate dashboard only")
    return p.parse_args()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(path)
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError(f"Expected object at {path}:{line_no}")
            rows.append(value)
    return rows


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(value, encoding="utf-8")
    os.replace(temporary, path)


def write_json(path: Path, value: Any) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    atomic_text(path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        stream.flush(); os.fsync(stream.fileno())


def normalize_text(value: str) -> str:
    return "".join(str(value).casefold().split())


def build_nodes(rows: list[dict[str, Any]], num_personas: int) -> tuple[list[dict[str, Any]], list[str]]:
    required = {"persona_id", "worry"}
    if rows and not required <= set(rows[0]):
        raise ValueError(f"Missing fields: {sorted(required - set(rows[0]))}")
    order = list(dict.fromkeys(str(row["persona_id"]) for row in rows))
    selected = order[:num_personas]
    nodes = []
    seen_ids = set()
    for row in rows:
        persona = str(row["persona_id"])
        if persona not in selected:
            continue
        base = str(row.get("sample_id") or hashlib.sha1(str(row["worry"]).encode()).hexdigest()[:12])
        node_id = f"{persona[:8]}:{base}"
        if node_id in seen_ids:
            raise ValueError(f"Duplicate node id: {node_id}")
        seen_ids.add(node_id)
        nodes.append({
            "node_id": node_id, "persona_id": persona, "worry": str(row["worry"]),
            "metadata": {key: row.get(key) for key in sorted(TAXONOMY_KEYS) if key in row},
        })
    return nodes, selected


def _unit(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector))
    if norm == 0:
        raise ValueError("Embedding vector has zero norm")
    return [x / norm for x in vector]


def embed_sentence_transformers(texts: list[str], model_name: str) -> list[list[float]]:
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as error:
        raise RuntimeError("sentence-transformers is not installed; use --embedding-backend ollama or install the existing project dependency") from error
    model = SentenceTransformer(model_name)
    return [list(map(float, row)) for row in model.encode(texts, normalize_embeddings=True, show_progress_bar=True)]


def embed_ollama(texts: list[str], model_name: str, base_url: str) -> list[list[float]]:
    """Use Ollama's current batch /api/embed API, with legacy fallback."""
    if not texts:
        return []
    root = base_url.rstrip("/")
    payload = json.dumps(
        {"model": model_name, "input": texts, "truncate": True},
        ensure_ascii=False,
    ).encode("utf-8")
    request = Request(
        root + "/api/embed",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=600) as response:
            body = json.loads(response.read().decode("utf-8"))
        vectors = body.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise RuntimeError(
                f"Ollama /api/embed returned {len(vectors) if isinstance(vectors, list) else 'invalid'} "
                f"vectors for {len(texts)} texts"
            )
        return [_unit([float(x) for x in vector]) for vector in vectors]
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        if error.code != 404:
            raise RuntimeError(
                f"Ollama embedding HTTP {error.code} for model {model_name!r}: {detail}"
            ) from error
        # Ollama versions predating /api/embed expose one-text /api/embeddings.
        legacy_vectors = []
        try:
            for text in texts:
                legacy_payload = json.dumps(
                    {"model": model_name, "prompt": text}, ensure_ascii=False
                ).encode("utf-8")
                legacy_request = Request(
                    root + "/api/embeddings",
                    data=legacy_payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(legacy_request, timeout=600) as response:
                    legacy_body = json.loads(response.read().decode("utf-8"))
                legacy_vectors.append(
                    _unit([float(x) for x in legacy_body["embedding"]])
                )
            return legacy_vectors
        except HTTPError as legacy_error:
            legacy_detail = legacy_error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                "Ollama embedding endpoints returned 404. Verify that Ollama is current "
                f"and that model {model_name!r} is installed (`ollama list` / "
                f"`ollama pull {model_name}`). Current endpoint detail: {detail}; "
                f"legacy detail: {legacy_detail}"
            ) from legacy_error
    except URLError as error:
        raise RuntimeError(
            f"Cannot connect to Ollama at {root}: {error.reason}"
        ) from error


def embedding_cache(nodes: list[dict[str, Any]], path: Path, embed: Callable[[list[str]], list[list[float]]], resume: bool, cache_identity: str = "unspecified") -> dict[str, list[float]]:
    cached = {row["node_id"]: row for row in read_jsonl(path)} if resume and path.exists() else {}
    missing = [node for node in nodes if node["node_id"] not in cached or cached[node["node_id"]].get("text_sha256") != hashlib.sha256(node["worry"].encode()).hexdigest() or cached[node["node_id"]].get("embedding_cache_identity") != cache_identity]
    if missing:
        vectors = embed([node["worry"] for node in missing])  # worry text only
        for node, vector in zip(missing, vectors):
            cached[node["node_id"]] = {"node_id": node["node_id"], "persona_id": node["persona_id"], "text_sha256": hashlib.sha256(node["worry"].encode()).hexdigest(), "embedding_cache_identity": cache_identity, "embedding": _unit(vector)}
        write_jsonl(path, (cached[node["node_id"]] for node in nodes))
    return {node_id: row["embedding"] for node_id, row in cached.items()}


def cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        raise ValueError("Embedding dimensions differ")
    return sum(x * y for x, y in zip(a, b)) / math.sqrt(sum(x*x for x in a) * sum(y*y for y in b))


def pairwise(nodes: list[dict[str, Any]], embeddings: dict[str, list[float]]) -> list[dict[str, Any]]:
    by_persona: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for node in nodes: by_persona[node["persona_id"]].append(node)
    pairs = []
    for persona, items in by_persona.items():
        for i, a in enumerate(items):
            for b in items[i + 1:]:
                pair_id = hashlib.sha256(f"{persona}|{a['node_id']}|{b['node_id']}".encode()).hexdigest()[:16]
                pairs.append({"persona_id": persona, "pair_id": pair_id, "node_a": a["node_id"], "node_b": b["node_id"], "worry_a": a["worry"], "worry_b": b["worry"], "similarity": round(cosine(embeddings[a["node_id"]], embeddings[b["node_id"]]), 8)})
    return pairs


def quantiles(values: list[float]) -> dict[str, float | None]:
    if not values: return {key: None for key in ("min", "p10", "p25", "median", "p75", "p90", "p95", "max")}
    ordered = sorted(values)
    def q(fraction: float) -> float:
        position = (len(ordered) - 1) * fraction; lo = int(position); hi = min(lo + 1, len(ordered) - 1)
        return ordered[lo] + (ordered[hi] - ordered[lo]) * (position - lo)
    return {"min": ordered[0], "p10": q(.1), "p25": q(.25), "median": q(.5), "p75": q(.75), "p90": q(.9), "p95": q(.95), "max": ordered[-1]}


def candidate_edges(pairs: list[dict[str, Any]], top_k: int, min_similarity: float | None) -> list[dict[str, Any]]:
    if top_k < 1: raise ValueError("top-k must be positive")
    adjacent: dict[str, list[tuple[float, str]]] = defaultdict(list)
    lookup = {}
    for pair in pairs:
        key = tuple(sorted((pair["node_a"], pair["node_b"])))
        lookup[key] = pair
        adjacent[pair["node_a"]].append((pair["similarity"], pair["node_b"]))
        adjacent[pair["node_b"]].append((pair["similarity"], pair["node_a"]))
    chosen = set()
    for node, neighbors in adjacent.items():
        eligible = [x for x in neighbors if min_similarity is None or x[0] >= min_similarity]
        for _, other in sorted(eligible, key=lambda x: (-x[0], x[1]))[:top_k]: chosen.add(tuple(sorted((node, other))))
    p95 = quantiles([p["similarity"] for p in pairs])["p95"]
    result = []
    for key in sorted(chosen):
        row = dict(lookup[key]); row["possible_paraphrase"] = bool(p95 is not None and row["similarity"] >= p95); result.append(row)
    return result


def axis_prompt(a: dict[str, Any], b: dict[str, Any], axis: str) -> str:
    filename = "temporal_judge_prompt.md" if axis == "temporal" else "context_judge_prompt.md"
    template_path = Path(__file__).with_name(filename)
    template = template_path.read_text(encoding="utf-8")
    return template.replace("{worry_a}", a["worry"]).replace("{worry_b}", b["worry"])


def edge_prompt(a: dict[str, Any], b: dict[str, Any]) -> str:
    """Backward-compatible alias for the Temporal Continuity prompt."""
    return axis_prompt(a, b, "temporal")


def parse_temporal_judgment(raw: str) -> dict[str, Any]:
    value = extract_json_object(raw); relation = str(value.get("relation", ""))
    if relation not in TEMPORAL_RELATIONS: raise ValueError(f"Invalid temporal relation: {relation}")
    direction = str(value.get("direction", ""))
    if direction not in DIRECTIONS: raise ValueError(f"Invalid direction: {direction}")
    bridge = str(value.get("bridge_requirement", ""))
    if bridge not in BRIDGE_REQUIREMENTS: raise ValueError(f"Invalid bridge requirement: {bridge}")
    confidence = float(value.get("confidence"));
    if not 0 <= confidence <= 1: raise ValueError("confidence must be 0..1")
    contradiction = value.get("contradiction")
    score = value.get("temporal_score")
    if score not in (0, 1, 2): raise ValueError("temporal_score must be 0, 1, or 2")
    if not isinstance(contradiction, bool): raise ValueError("contradiction must be a JSON boolean")
    return {"temporal_score": score, "relation": relation, "direction": direction, "shared_context": value.get("shared_context"), "bridge_requirement": bridge, "contradiction": contradiction, "reason": str(value.get("reason") or ""), "confidence": confidence, "judge_schema_version": TEMPORAL_SCHEMA_VERSION}


def parse_edge_judgment(raw: str) -> dict[str, Any]:
    """Backward-compatible alias for Temporal Continuity parsing."""
    return parse_temporal_judgment(raw)


def parse_composition_judgment(raw: str) -> dict[str, Any]:
    value = extract_json_object(raw)
    score = value.get("composition_score")
    if score not in (0, 1, 2): raise ValueError("composition_score must be 0, 1, or 2")
    interaction = str(value.get("interaction_type", "")); redundancy = str(value.get("redundancy", "")); bridge = str(value.get("bridge_requirement", ""))
    if interaction not in INTERACTION_TYPES: raise ValueError(f"Invalid interaction type: {interaction}")
    if redundancy not in REDUNDANCY_LEVELS: raise ValueError(f"Invalid redundancy: {redundancy}")
    if bridge not in BRIDGE_REQUIREMENTS: raise ValueError(f"Invalid bridge requirement: {bridge}")
    confidence = float(value.get("confidence"))
    if not 0 <= confidence <= 1: raise ValueError("confidence must be 0..1")
    contradiction = value.get("contradiction"); emergent = value.get("emergent_worry_possible"); dependency = value.get("context_dependency"); quality = value.get("generation_quality")
    if not isinstance(contradiction, bool) or not isinstance(emergent, bool) or not isinstance(dependency, dict) or not isinstance(quality, dict): raise ValueError("Invalid composition boolean/context_dependency/generation_quality fields")
    if not isinstance(dependency.get("both_needed"), bool): raise ValueError("context_dependency.both_needed must be boolean")
    for key in ("context_a_used", "context_b_used"):
        if dependency.get(key) is not None and not isinstance(dependency[key], str): raise ValueError(f"context_dependency.{key} must be string or null")
    for key in COMPOSITION_QUALITY_DIMENSIONS:
        if quality.get(key) not in (0, 1, 2): raise ValueError(f"generation_quality.{key} must be 0, 1, or 2")
    if not isinstance(quality.get("recap_failure"), bool): raise ValueError("generation_quality.recap_failure must be boolean")
    failure_reasons = quality.get("failure_reasons")
    if not isinstance(failure_reasons, list) or not all(isinstance(item, str) for item in failure_reasons): raise ValueError("generation_quality.failure_reasons must be a string array")
    if emergent and (not isinstance(value.get("trigger"), str) or not value["trigger"].strip() or not isinstance(value.get("emergent_worry"), str) or not value["emergent_worry"].strip()):
        raise ValueError("emergent_worry_possible=true requires non-empty trigger and emergent_worry")
    return {"composition_score": score, "interaction_type": interaction, "shared_anchor": value.get("shared_anchor"), "redundancy": redundancy, "bridge_requirement": bridge, "contradiction": contradiction, "emergent_worry_possible": emergent, "trigger": value.get("trigger"), "emergent_worry": value.get("emergent_worry"), "context_dependency": {key: dependency.get(key) for key in ("context_a_used", "context_b_used", "both_needed")}, "generation_quality": {**{key: quality[key] for key in COMPOSITION_QUALITY_DIMENSIONS}, "recap_failure": quality["recap_failure"], "failure_reasons": failure_reasons}, "confidence": confidence, "reason": str(value.get("reason") or ""), "judge_schema_version": COMPOSITION_SCHEMA_VERSION}


def judge_axis(candidates: list[dict[str, Any]], nodes: list[dict[str, Any]], path: Path, generator: Any, resume: bool, axis: str) -> list[dict[str, Any]]:
    node_map = {n["node_id"]: n for n in nodes}
    schema = TEMPORAL_SCHEMA_VERSION if axis == "temporal" else COMPOSITION_SCHEMA_VERSION
    parser = parse_temporal_judgment if axis == "temporal" else parse_composition_judgment
    existing = read_jsonl(path) if resume and path.exists() else []
    if not resume and path.exists():
        write_jsonl(path, [])
    cache = {(r["node_a"], r["node_b"]): r for r in existing if r.get("judge_schema_version") == schema}
    if resume and path.exists() and len(cache) != len(existing):
        legacy = [row for row in existing if row.get("judge_schema_version") != schema]
        if legacy:
            write_jsonl(path.with_name(path.stem + "_legacy_schema.jsonl"), legacy)
        write_jsonl(path, cache.values())
    for index, edge in enumerate(candidates, 1):
        key = (edge["node_a"], edge["node_b"])
        if key in cache: continue
        raw = generator.generate(axis_prompt(node_map[key[0]], node_map[key[1]], axis), max_new_tokens=1024 if axis == "composition" else 512, temperature=0.0, seed=(3407 if axis == "temporal" else 5407) + index)
        judged = {**edge, **parser(raw)}; append_jsonl(path, judged); cache[key] = judged
        score = judged["temporal_score"] if axis == "temporal" else judged["composition_score"]
        print(f"[{axis.upper()} {index}/{len(candidates)}] score={score} confidence={judged['confidence']:.2f}", flush=True)
    return [cache[(e["node_a"], e["node_b"])] for e in candidates if (e["node_a"], e["node_b"]) in cache]


def judge_edges(candidates: list[dict[str, Any]], nodes: list[dict[str, Any]], path: Path, generator: Any, resume: bool) -> list[dict[str, Any]]:
    return judge_axis(candidates, nodes, path, generator, resume, "temporal")


def accept_temporal(edge: dict[str, Any], confidence_min: float) -> bool:
    return edge["temporal_score"] == 2 and edge["relation"] in TEMPORAL_STRONG_RELATIONS and edge["bridge_requirement"] in {"NONE", "LOW"} and not edge["contradiction"] and edge["confidence"] >= confidence_min


def accept_composition(edge: dict[str, Any], confidence_min: float) -> bool:
    return edge["composition_score"] == 2 and edge["redundancy"] != "HIGH" and not edge["contradiction"] and edge["context_dependency"]["both_needed"] and edge["confidence"] >= confidence_min


def connected_components(node_ids: list[str], edges: list[dict[str, Any]]) -> list[list[str]]:
    adjacency = {node: set() for node in node_ids}
    for edge in edges: adjacency[edge["node_a"]].add(edge["node_b"]); adjacency[edge["node_b"]].add(edge["node_a"])
    result, seen = [], set()
    for start in sorted(node_ids):
        if start in seen: continue
        component, queue = [], deque([start]); seen.add(start)
        while queue:
            node = queue.popleft(); component.append(node)
            for other in sorted(adjacency[node]):
                if other not in seen: seen.add(other); queue.append(other)
        result.append(component)
    return result


def split_component(component: list[str], edges: list[dict[str, Any]], max_size: int = 5) -> list[list[str]]:
    if len(component) <= max_size: return [component]
    edge_score = {frozenset((e["node_a"], e["node_b"])): e["confidence"] for e in edges}
    remaining, groups = set(component), []
    while remaining:
        seed = max(remaining, key=lambda n: (sum(edge_score.get(frozenset((n, x)), 0) for x in remaining - {n}), n))
        group = [seed]; remaining.remove(seed)
        while remaining and len(group) < max_size:
            candidate = max(remaining, key=lambda n: (sum(edge_score.get(frozenset((n, x)), 0) for x in group) / len(group), n))
            if not any(frozenset((candidate, x)) in edge_score for x in group): break
            group.append(candidate); remaining.remove(candidate)
        groups.append(sorted(group))
    return groups


def make_groups(nodes: list[dict[str, Any]], accepted: list[dict[str, Any]], group_axis: str = "temporal") -> tuple[list[dict[str, Any]], list[str]]:
    edge_by_persona: dict[str, list[dict[str, Any]]] = defaultdict(list)
    nodes_by_persona: dict[str, list[str]] = defaultdict(list)
    node_persona = {n["node_id"]: n["persona_id"] for n in nodes}
    for n in nodes: nodes_by_persona[n["persona_id"]].append(n["node_id"])
    for e in accepted:
        if node_persona[e["node_a"]] != node_persona[e["node_b"]]: raise ValueError("Cross-persona edge")
        edge_by_persona[node_persona[e["node_a"]]].append(e)
    groups, ungrouped = [], []
    for persona, ids in nodes_by_persona.items():
        index = 0
        for component in connected_components(ids, edge_by_persona[persona]):
            for member_ids in split_component(component, edge_by_persona[persona]):
                if len(member_ids) < 2: ungrouped.extend(member_ids); continue
                index += 1; member_set = set(member_ids)
                internal = [e for e in edge_by_persona[persona] if e["node_a"] in member_set and e["node_b"] in member_set]
                similarities = [e["similarity"] for e in internal]; confidences = [e["confidence"] for e in internal]
                possible = len(member_ids) * (len(member_ids)-1) / 2
                groups.append({"group_id": f"{persona[:8]}-{group_axis[0]}g{index:02d}", "axis": group_axis, "persona_id": persona, "node_ids": member_ids, "group_size": len(member_ids), "mean_embedding_similarity": statistics.fmean(similarities), "min_embedding_similarity": min(similarities), "mean_judge_confidence": statistics.fmean(confidences), "min_judge_confidence": min(confidences), "edge_count": len(internal), "density": len(internal)/possible, "generation_eligible": 3 <= len(member_ids) <= 5})
    flat = [node for group in groups for node in group["node_ids"]]
    if len(flat) != len(set(flat)): raise RuntimeError("A node appears in multiple groups")
    return groups, sorted(ungrouped)


def coherence_prompt(group: dict[str, Any], node_map: dict[str, dict[str, Any]]) -> str:
    worries = "\n".join(f"- [{node}] {node_map[node]['worry']}" for node in group["node_ids"])
    return f"""다음 동일 사용자의 고민들을 큰 사실 왜곡 없이 하나의 longitudinal life thread로 연결할 수 있는지 판단하세요. taxonomy나 demographic 추측을 사용하지 마세요.\n\n{worries}\n\nJSON 하나만 출력하세요: {{"coherent":true,"coherence_score":0.9,"thread_theme":"짧은 주제","problematic_nodes":[],"recommended_remove_nodes":[],"reason":"근거"}}"""


def judge_coherence(groups: list[dict[str, Any]], nodes: list[dict[str, Any]], path: Path, generator: Any, resume: bool) -> list[dict[str, Any]]:
    node_map = {n["node_id"]: n for n in nodes}; cache = {r["group_id"]: r for r in read_jsonl(path)} if resume and path.exists() else {}
    for index, group in enumerate(groups, 1):
        if group["group_id"] in cache: continue
        raw = generator.generate(coherence_prompt(group, node_map), max_new_tokens=640, temperature=0.0, seed=4407 + index)
        value = extract_json_object(raw); score = float(value.get("coherence_score"))
        if not 0 <= score <= 1: raise ValueError("coherence_score must be 0..1")
        valid_nodes = set(group["node_ids"])
        row = {"group_id": group["group_id"], "persona_id": group["persona_id"], "coherent": bool(value.get("coherent")), "coherence_score": score, "thread_theme": str(value.get("thread_theme") or ""), "problematic_nodes": [x for x in value.get("problematic_nodes", []) if x in valid_nodes], "recommended_remove_nodes": [x for x in value.get("recommended_remove_nodes", []) if x in valid_nodes], "reason": str(value.get("reason") or "")}
        append_jsonl(path, row); cache[group["group_id"]] = row
    return [cache[g["group_id"]] for g in groups if g["group_id"] in cache]


def statistics_payload(nodes: list[dict[str, Any]], pairs: list[dict[str, Any]], candidates: list[dict[str, Any]], temporal_judged: list[dict[str, Any]], composition_judged: list[dict[str, Any]], temporal_accepted: list[dict[str, Any]], composition_accepted: list[dict[str, Any]], temporal_groups: list[dict[str, Any]], composition_groups: list[dict[str, Any]], temporal_ungrouped: list[str], composition_ungrouped: list[str], coherence: list[dict[str, Any]], selected: list[str]) -> dict[str, Any]:
    by_persona = {}
    for persona in selected:
        pn = [n for n in nodes if n["persona_id"] == persona]; pp = [p for p in pairs if p["persona_id"] == persona]; pc = [e for e in candidates if e["persona_id"] == persona]
        possible = len(pn)*(len(pn)-1)/2
        ta = [e for e in temporal_accepted if e["persona_id"] == persona]; ca = [e for e in composition_accepted if e["persona_id"] == persona]; tg = [g for g in temporal_groups if g["persona_id"] == persona]; cg = [g for g in composition_groups if g["persona_id"] == persona]
        by_persona[persona] = {"atomic_worries": len(pn), "pair_count": len(pp), "candidate_edges": len(pc), "temporal_accepted_edges": len(ta), "composition_accepted_edges": len(ca), "temporal_graph_density": len(ta)/possible if possible else 0, "composition_graph_density": len(ca)/possible if possible else 0, "temporal_group_count": len(tg), "composition_group_count": len(cg), "temporal_ungrouped": sum(n["node_id"] in temporal_ungrouped for n in pn), "composition_ungrouped": sum(n["node_id"] in composition_ungrouped for n in pn)}
    temporal_map = {(e["node_a"], e["node_b"]): e for e in temporal_judged}; composition_map = {(e["node_a"], e["node_b"]): e for e in composition_judged}; joint_keys = set(temporal_map) & set(composition_map)
    quadrants = Counter(("TEMPORAL_HIGH" if temporal_map[k]["temporal_score"] == 2 else "TEMPORAL_LOW", "COMPOSITION_HIGH" if composition_map[k]["composition_score"] == 2 else "COMPOSITION_LOW") for k in joint_keys)
    return {"input_complete_10x13": len(selected)==10 and all(v["atomic_worries"]==13 for v in by_persona.values()), "persona": by_persona, "overall": {"atomic_worries": len(nodes), "similarity_distribution": quantiles([p["similarity"] for p in pairs]), "total_pairs": len(pairs), "candidate_pairs": len(candidates), "candidate_retention": len(candidates)/len(pairs) if pairs else 0, "temporal": {"judged": len(temporal_judged), "score_distribution": dict(Counter(e["temporal_score"] for e in temporal_judged)), "relation_distribution": dict(Counter(e["relation"] for e in temporal_judged)), "accepted_edges": len(temporal_accepted), "groups": len(temporal_groups)}, "composition": {"judged": len(composition_judged), "score_distribution": dict(Counter(e["composition_score"] for e in composition_judged)), "interaction_distribution": dict(Counter(e["interaction_type"] for e in composition_judged)), "redundancy_distribution": dict(Counter(e["redundancy"] for e in composition_judged)), "generation_quality_mean": {key: statistics.fmean(e["generation_quality"][key] for e in composition_judged) if composition_judged else None for key in COMPOSITION_QUALITY_DIMENSIONS}, "recap_failure_count": sum(e["generation_quality"]["recap_failure"] for e in composition_judged), "accepted_edges": len(composition_accepted), "groups": len(composition_groups)}, "quadrant_distribution": {"|".join(key): value for key, value in quadrants.items()}, "coherence_distribution": quantiles([x["coherence_score"] for x in coherence])}}


def build_annotation_sample(pairs: list[dict[str, Any]], nodes: list[dict[str, Any]], temporal_judged: list[dict[str, Any]], composition_judged: list[dict[str, Any]] | None = None, per_bin: int = 8, seed: int = 3407) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return blinded HTML rows and a private calibration manifest."""
    if per_bin < 1: raise ValueError("annotation-per-bin must be positive")
    node_map = {n["node_id"]: n for n in nodes}
    temporal_map = {(r["node_a"], r["node_b"]): r for r in temporal_judged}; composition_map = {(r["node_a"], r["node_b"]): r for r in (composition_judged or [])}
    ordered = sorted(pairs, key=lambda r: (r["similarity"], r["persona_id"], r["node_a"], r["node_b"]))
    bins: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for index, pair in enumerate(ordered):
        bin_index = min(4, int(index * 5 / max(1, len(ordered))))
        bins[bin_index].append(pair)
    labels = ("LOW", "MID_LOW", "MID", "MID_HIGH", "HIGH")
    selected = []
    for bin_index in range(5):
        rows = list(bins[bin_index]); random.Random(seed + bin_index).shuffle(rows)
        positives = [r for r in rows if temporal_map.get((r["node_a"], r["node_b"]), {}).get("temporal_score") == 2]
        negatives = [r for r in rows if (r["node_a"], r["node_b"]) in temporal_map and temporal_map[(r["node_a"], r["node_b"])].get("temporal_score") != 2]
        def composition_diverse(bucket: list[dict[str, Any]]) -> list[dict[str, Any]]:
            high = [r for r in bucket if composition_map.get((r["node_a"], r["node_b"]), {}).get("composition_score") == 2]
            low = [r for r in bucket if r not in high]
            mixed = []
            while high or low:
                if high: mixed.append(high.pop())
                if low: mixed.append(low.pop())
            return mixed
        positives, negatives = composition_diverse(positives), composition_diverse(negatives)
        unknown = [r for r in rows if (r["node_a"], r["node_b"]) not in temporal_map]
        positive_target = per_bin // 2
        negative_target = per_bin - positive_target
        chosen = positives[:positive_target] + negatives[:negative_target]
        chosen_keys = {(r["node_a"], r["node_b"]) for r in chosen}
        remainder = [r for r in positives + negatives + unknown if (r["node_a"], r["node_b"]) not in chosen_keys]
        chosen.extend(remainder[: max(0, per_bin - len(chosen))])
        random.Random(seed + 100 + bin_index).shuffle(chosen)
        selected.extend((labels[bin_index], row) for row in chosen[:per_bin])
    blinded, manifest = [], []
    for sequence, (bin_label, pair) in enumerate(selected, 1):
        pair_id = pair.get("pair_id") or hashlib.sha256(f"{pair['persona_id']}|{pair['node_a']}|{pair['node_b']}".encode()).hexdigest()[:16]
        blinded.append({"pair_id": pair_id, "worry_a": node_map[pair["node_a"]]["worry"], "worry_b": node_map[pair["node_b"]]["worry"]})
        key = (pair["node_a"], pair["node_b"])
        manifest.append({"pair_id": pair_id, "sequence": sequence, "persona_id": pair["persona_id"], "node_a": pair["node_a"], "node_b": pair["node_b"], "similarity_bin": bin_label, "embedding_similarity": pair["similarity"], "temporal_judge": temporal_map.get(key), "composition_judge": composition_map.get(key)})
    return blinded, manifest


def render_annotation_html(path: Path, blinded_rows: list[dict[str, Any]]) -> None:
    data = json.dumps(blinded_rows, ensure_ascii=False).replace("</", "<\\/")
    template = r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Dual-axis Pair Annotation</title><style>
*{box-sizing:border-box}body{margin:0;background:#f3f5f8;color:#182033;font:16px/1.55 system-ui,sans-serif}header{position:sticky;top:0;background:#fff;border-bottom:1px solid #dce1ea;padding:14px 24px}.bar,main{max-width:1200px;margin:auto}.bar{display:flex;gap:12px;align-items:center}.progress{height:8px;background:#e6eaf0;flex:1;border-radius:9px;overflow:hidden}.progress i{display:block;height:100%;background:#2457d6}main{padding:24px}.panel,.notice{background:#fff;border:1px solid #dce1ea;border-radius:12px;padding:18px;margin-bottom:16px}.compare{display:grid;grid-template-columns:1fr 1fr;gap:16px}.worry{min-height:180px;padding:20px;background:#f8fafc;border:2px solid #dce4ef;border-radius:10px;white-space:pre-wrap}.axis{margin-top:20px;padding-top:14px;border-top:1px solid #dde3ec}.choices{display:flex;gap:9px;margin-top:8px}button{font:inherit;padding:9px 17px;border:1px solid #aab4c5;background:white;border-radius:8px;cursor:pointer}button.selected,.primary{background:#2457d6;color:white;border-color:#2457d6}.footer{display:flex;justify-content:space-between;margin-top:22px}.muted{color:#68748b}@media(max-width:700px){.compare{grid-template-columns:1fr}}</style></head><body><header><div class="bar"><strong>Dual-axis Annotation</strong><span id="count"></span><div class="progress"><i id="progress"></i></div><button id="csv">CSV</button><button id="json">JSON</button></div></header><main><div class="notice">Worry 원문만 보고 두 축을 독립적으로 평가하세요. Similarity, Judge, Situation, Emotion은 숨겨져 있습니다.</div><div class="panel"><div class="compare"><div class="worry"><b>WORRY A</b><p id="a"></p></div><div class="worry"><b>WORRY B</b><p id="b"></p></div></div><div class="axis"><b>Temporal Continuity</b><div class="muted">2 자연스럽게 같은 thread · 1 가능하지만 약함 · 0 별개 thread</div><div class="choices" data-axis="temporal"><button data-score="2">2</button><button data-score="1">1</button><button data-score="0">0</button></div></div><div class="axis"><b>Context Composability</b><div class="muted">2 두 context가 모두 필요한 새 갈등 · 1 약한 결합 · 0 결합 가치 없음</div><div class="choices" data-axis="composition"><button data-score="2">2</button><button data-score="1">1</button><button data-score="0">0</button></div></div><div class="footer"><button id="prev">← 이전</button><button id="next" class="primary">저장하고 다음 →</button></div></div></main><script>
const rows=__DATA__,key='dual-axis-pair-annotations-v1',state=JSON.parse(localStorage.getItem(key)||'{}');let index=0;const $=s=>document.querySelector(s),score=a=>document.querySelector(`[data-axis="${a}"] .selected`)?.dataset.score??'';function collect(){const r=rows[index];if(!r)return;state[r.pair_id]={pair_id:r.pair_id,human_temporal_score:score('temporal'),human_composition_score:score('composition'),annotated_at:new Date().toISOString()};localStorage.setItem(key,JSON.stringify(state))}function render(){const r=rows[index];if(!r)return;const v=state[r.pair_id]||{};$('#a').textContent=r.worry_a;$('#b').textContent=r.worry_b;document.querySelectorAll('[data-score]').forEach(b=>{const field=b.parentElement.dataset.axis==='temporal'?'human_temporal_score':'human_composition_score';b.classList.toggle('selected',String(v[field])===b.dataset.score)});$('#count').textContent=`${index+1}/${rows.length} · 완료 ${Object.values(state).filter(x=>x.human_temporal_score!==''&&x.human_composition_score!=='').length}`;$('#progress').style.width=`${rows.length?(index+1)/rows.length*100:0}%`}document.querySelectorAll('[data-score]').forEach(b=>b.onclick=()=>{b.parentElement.querySelectorAll('button').forEach(x=>x.classList.remove('selected'));b.classList.add('selected');collect()});$('#next').onclick=()=>{collect();if(index<rows.length-1)index++;render()};$('#prev').onclick=()=>{collect();if(index>0)index--;render()};function dl(name,type,text){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type}));a.download=name;a.click()}$('#json').onclick=()=>{collect();dl('dual_axis_human_annotations.json','application/json',JSON.stringify(Object.values(state),null,2))};$('#csv').onclick=()=>{collect();const cols=['pair_id','human_temporal_score','human_composition_score','annotated_at'],q=v=>'"'+String(v??'').replaceAll('"','""')+'"';dl('dual_axis_human_annotations.csv','text/csv;charset=utf-8','\ufeff'+cols.join(',')+'\n'+Object.values(state).map(r=>cols.map(c=>q(r[c])).join(',')).join('\n'))};render();</script></body></html>'''
    atomic_text(path, template.replace("__DATA__", data))


def render_html(path: Path, payload: dict[str, Any]) -> None:
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    template = r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Semantic Grouping Review</title><style>
:root{--bg:#0b1020;--panel:#151c31;--ink:#edf2ff;--muted:#9eabc9;--line:#2b385c;--accent:#77d5b5;--warn:#ffcb6b;--bad:#ff7b89}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 system-ui,sans-serif}header{padding:22px 28px;border-bottom:1px solid var(--line);position:sticky;top:0;background:#0b1020ee;z-index:5}main{max-width:1700px;margin:auto;padding:24px}.toolbar{display:flex;gap:12px;align-items:center;flex-wrap:wrap}select,input{background:var(--panel);color:var(--ink);border:1px solid var(--line);padding:8px;border-radius:7px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin:16px 0}.metric,.card,section{background:var(--panel);border:1px solid var(--line);border-radius:10px}.metric{padding:12px}.metric b{font-size:22px;display:block}.card{padding:13px;margin:8px 0}section{padding:18px;margin:18px 0}h2{margin:0 0 12px}small,.muted{color:var(--muted)}.badge{display:inline-block;padding:2px 7px;border-radius:99px;background:#263557;margin:2px}.ok{color:var(--accent)}.warn{color:var(--warn)}.bad{color:var(--bad)}table{width:100%;border-collapse:collapse}th,td{padding:10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{cursor:pointer;position:sticky;top:74px;background:var(--panel);z-index:2}.scroll{max-height:680px;overflow:auto}.worry-cell{min-width:300px;width:36%;white-space:normal;overflow-wrap:anywhere}.node-ref{display:block;color:var(--muted);font:11px/1.3 ui-monospace,monospace;margin-bottom:6px}.score-cell{white-space:nowrap;text-align:center}.reason-cell{min-width:260px;max-width:420px}.pair-row:hover td{background:#1b2642}svg{width:100%;height:620px;background:#0e1528;border-radius:8px}.edge{stroke:#7180aa;stroke-opacity:.55}.node{fill:#77d5b5;stroke:#fff;cursor:pointer}.group{border-left:4px solid var(--accent)}#tip{position:fixed;display:none;max-width:420px;background:#050814;border:1px solid var(--line);padding:10px;border-radius:8px;z-index:20;pointer-events:none}</style></head><body><header><div class="toolbar"><strong>Semantic grouping review</strong><label>Persona <select id="persona"></select></label><span id="status"></span></div></header><main><div id="summary"></div><section><h2>A. Atomic worries</h2><div id="nodes"></div></section><section><h2>B. Pairwise similarity</h2><p class="muted">Worry A와 B 원문을 좌우로 비교할 수 있습니다. 정렬하려면 헤더를 클릭하세요. taxonomy metadata는 표시 전용이며 grouping에 사용되지 않았습니다.</p><div class="scroll"><table id="pairs"></table></div></section><section><h2>C. LLM edges</h2><p class="muted">Candidate pair 원문과 LLM 판정 근거를 한 행에서 함께 비교합니다.</p><div class="scroll"><table id="edges"></table></div></section><section><h2>D. Graph</h2><svg id="graph"></svg></section><section><h2>E. Groups</h2><div id="groups"></div></section></main><div id="tip"></div><script>
const D=__DATA__, $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const personas=D.selected; $('#persona').innerHTML=personas.map((p,i)=>`<option value="${esc(p)}">${i+1}. ${esc(p.slice(0,12))}</option>`).join('');
const overview=document.createElement('section'); overview.innerHTML='<h2>10-persona overview</h2><div class="scroll"><table id="overview"></table></div>'; document.querySelector('main').prepend(overview);
table($('#overview'),[['Persona',r=>esc(r.id.slice(0,12))],['Atomic',r=>r.atomic],['Pairs',r=>r.pairs],['Candidates',r=>r.candidates],['Accepted',r=>r.accepted],['Groups',r=>r.groups],['Ungrouped',r=>r.ungrouped],['Graph density',r=>r.density.toFixed(3)]],personas.map(id=>{const s=D.statistics.persona[id];return{id,atomic:s.atomic_worries,pairs:s.pair_count,candidates:s.candidate_edges,accepted:s.accepted_edges,groups:s.group_count,ungrouped:s.ungrouped,density:s.graph_density}}));
function table(el,cols,rows){el.innerHTML='<thead><tr>'+cols.map(c=>`<th class="${c[3]||''}">${c[0]}</th>`).join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr class="pair-row">'+cols.map(c=>`<td class="${c[3]||''}">${c[1](r)}</td>`).join('')+'</tr>').join('')+'</tbody>'; [...el.querySelectorAll('th')].forEach((th,i)=>th.onclick=()=>{rows.sort((a,b)=>String(cols[i][2]?.(b)??cols[i][1](b)).localeCompare(String(cols[i][2]?.(a)??cols[i][1](a)),undefined,{numeric:true}));table(el,cols,rows)})}
function render(){const p=$('#persona').value,n=D.nodes.filter(x=>x.persona_id===p),pairs=D.pairs.filter(x=>x.persona_id===p),cand=new Map(D.candidates.filter(x=>x.persona_id===p).map(x=>[[x.node_a,x.node_b].sort().join('|'),x])),jud=D.judged.filter(x=>x.persona_id===p),acc=D.accepted.filter(x=>x.persona_id===p),groups=D.groups.filter(x=>x.persona_id===p),stat=D.statistics.persona[p];
$('#status').innerHTML=D.statistics.input_complete_10x13?'<span class="ok">10×13 complete</span>':'<span class="warn">입력 미완성 — 생성 완료 후 재실행 필요</span>'; $('#summary').innerHTML='<div class="grid">'+Object.entries({Atomic:stat.atomic_worries,Pairs:stat.pair_count,Candidates:stat.candidate_edges,Accepted:stat.accepted_edges,Groups:stat.group_count,Ungrouped:stat.ungrouped}).map(([k,v])=>`<div class="metric"><small>${k}</small><b>${v}</b></div>`).join('')+'</div>';
$('#nodes').innerHTML=n.map(x=>`<div class="card"><b>${esc(x.node_id)}</b><p>${esc(x.worry)}</p><small>검수 전용 metadata (grouping 미사용): ${esc(JSON.stringify(x.metadata))}</small></div>`).join(''); const nm=new Map(n.map(x=>[x.node_id,x]));
const worryCell=id=>`<span class="node-ref">${esc(id)}</span>${esc(nm.get(id)?.worry||'')}`;
table($('#pairs'),[['Worry A',r=>worryCell(r.node_a),r=>nm.get(r.node_a)?.worry,'worry-cell'],['Worry B',r=>worryCell(r.node_b),r=>nm.get(r.node_b)?.worry,'worry-cell'],['Similarity',r=>r.similarity.toFixed(4),r=>r.similarity,'score-cell'],['Candidate',r=>cand.has([r.node_a,r.node_b].sort().join('|'))?'✓':'',null,'score-cell'],['Paraphrase?',r=>cand.get([r.node_a,r.node_b].sort().join('|'))?.possible_paraphrase?'⚑':'',null,'score-cell'],['Exact dup?',r=>cand.get([r.node_a,r.node_b].sort().join('|'))?.normalized_exact_duplicate?'⚑':'',null,'score-cell']],[...pairs]);
table($('#edges'),[['Worry A',r=>worryCell(r.node_a),r=>nm.get(r.node_a)?.worry,'worry-cell'],['Worry B',r=>worryCell(r.node_b),r=>nm.get(r.node_b)?.worry,'worry-cell'],['Similarity',r=>r.similarity.toFixed(4),r=>r.similarity,'score-cell'],['Temporal score',r=>r.temporal_score,null,'score-cell'],['Relation',r=>esc(r.relation)],['Direction',r=>esc(r.direction)],['Bridge',r=>esc(r.bridge_requirement)],['Contradiction',r=>r.contradiction?'⚑':'',null,'score-cell'],['Confidence',r=>r.confidence.toFixed(2),r=>r.confidence,'score-cell'],['Shared context',r=>esc(r.shared_context)],['Reason',r=>esc(r.reason),null,'reason-cell']],[...jud]); draw(n,acc,nm);
const coh=new Map(D.coherence.map(x=>[x.group_id,x])); $('#groups').innerHTML=groups.map(g=>{const c=coh.get(g.group_id);return `<div class="card group"><b>${esc(g.group_id)}</b> <span class="badge">size ${g.group_size}</span> <span class="badge">density ${g.density.toFixed(2)}</span><p>${c?`Theme: ${esc(c.thread_theme)} · Coherence ${c.coherence_score.toFixed(2)} · ${c.coherent?'PASS':'FAIL'}`:'Coherence judge pending'}</p><small>mean sim ${g.mean_embedding_similarity.toFixed(3)} / min sim ${g.min_embedding_similarity.toFixed(3)} / mean judge ${g.mean_judge_confidence.toFixed(3)}</small>`+g.node_ids.map(id=>`<p>• <b>${esc(id)}</b> ${esc(nm.get(id)?.worry)}</p>`).join('')+'</div>'}).join('')+`<div class="card"><b>UNGROUPED</b>${D.ungrouped.filter(id=>nm.has(id)).map(id=>`<p>• ${esc(id)} ${esc(nm.get(id).worry)}</p>`).join('')}</div>`}
function draw(nodes,edges,nm){const svg=$('#graph'),w=svg.clientWidth||1000,h=620,cx=w/2,cy=h/2,r=Math.min(w,h)*.38,pos=new Map(nodes.map((n,i)=>[n.node_id,{x:cx+r*Math.cos(2*Math.PI*i/nodes.length),y:cy+r*Math.sin(2*Math.PI*i/nodes.length)}]));svg.innerHTML=edges.map(e=>{let a=pos.get(e.node_a),b=pos.get(e.node_b);return `<line class="edge" x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke-width="${1+4*e.confidence}"><title>${esc(e.relation)} sim=${e.similarity} confidence=${e.confidence}</title></line>`}).join('')+nodes.map(n=>{let q=pos.get(n.node_id);return `<circle class="node" data-id="${esc(n.node_id)}" cx="${q.x}" cy="${q.y}" r="9"><title>${esc(n.node_id+'\n'+n.worry)}</title></circle>`}).join('')}
$('#persona').onchange=render; render();</script></body></html>'''
    atomic_text(path, template.replace("__DATA__", data))


def render_dual_axis_html(path: Path, payload: dict[str, Any]) -> None:
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    template = r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Temporal × Composition Review</title><style>
:root{--bg:#0b1020;--p:#151c31;--ink:#edf2ff;--muted:#9eabc9;--line:#304064;--t:#78d7ba;--c:#c39cff}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 system-ui}header{position:sticky;top:0;background:#0b1020ee;padding:16px 24px;border-bottom:1px solid var(--line);z-index:5}main{max-width:1800px;margin:auto;padding:20px}select{margin-left:10px;background:var(--p);color:var(--ink);padding:7px;border:1px solid var(--line)}section{background:var(--p);border:1px solid var(--line);border-radius:10px;padding:16px;margin:16px 0}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:9px}.metric,.worry{padding:12px;background:#10172a;border:1px solid var(--line);border-radius:8px}.metric b{font-size:21px;display:block}.compare{display:grid;grid-template-columns:1fr 1fr;gap:10px}.scroll{overflow:auto;max-height:680px}table{width:100%;border-collapse:collapse}th,td{padding:9px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left}th{position:sticky;top:0;background:var(--p)}.wc{min-width:290px;width:31%}.muted{color:var(--muted)}.t{color:var(--t)}.c{color:var(--c)}svg{width:100%;height:540px;background:#0d1426}.edge-t{stroke:var(--t);stroke-opacity:.55}.edge-c{stroke:var(--c);stroke-opacity:.55}.edge-hit{stroke:transparent;stroke-width:16;pointer-events:stroke;cursor:help}.node{fill:#fff;cursor:help}.badge{display:inline-block;padding:2px 7px;border-radius:10px;background:#293858;margin:2px}.graph-tip{display:none;position:fixed;z-index:50;pointer-events:none;width:min(480px,calc(100vw - 24px));max-height:70vh;overflow:auto;padding:13px 15px;border:1px solid #53658f;border-radius:9px;background:#070c18f2;color:var(--ink);box-shadow:0 12px 35px #000a;white-space:pre-wrap}.graph-tip b{color:#fff}.graph-tip .t{color:var(--t)}.graph-tip .c{color:var(--c)}@media(max-width:700px){.compare{grid-template-columns:1fr}}</style></head><body><header><b>Temporal Continuity × Context Composability</b><select id="persona"></select></header><main><div id="summary"></div><section><h2>1. Atomic worries</h2><div id="nodes" class="grid"></div></section><section><h2>2. Pairwise similarity</h2><div class="scroll"><table id="pairs"></table></div></section><section><h2 class="t">3. Temporal Continuity Judge</h2><div class="scroll"><table id="temporal"></table></div></section><section><h2 class="c">4. Context Composability Judge</h2><div class="scroll"><table id="composition"></table></div></section><section><h2>5. Joint quadrant</h2><div id="quadrants" class="grid"></div></section><section><h2 class="t">6. Temporal Graph</h2><svg id="tg"></svg></section><section><h2 class="c">7. Composition Graph</h2><svg id="cg"></svg></section><section><h2>8. Groups</h2><div class="compare"><div><h3 class="t">Temporal</h3><div id="tgroups"></div></div><div><h3 class="c">Composition</h3><div id="cgroups"></div></div></div></section></main><div id="graphTip" class="graph-tip"></div><script>
const D=__DATA__,$=s=>document.querySelector(s),e=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));$('#persona').innerHTML=D.selected.map((p,i)=>`<option value="${e(p)}">${i+1}. ${e(p.slice(0,12))}</option>`).join('');function tbl(el,cols,rows){el.innerHTML='<tr>'+cols.map(c=>`<th>${c[0]}</th>`).join('')+'</tr>'+rows.map(r=>'<tr>'+cols.map(c=>`<td class="${c[2]||''}">${c[1](r)}</td>`).join('')+'</tr>').join('')}const tip=$('#graphTip');function tipText(x,axis){if(axis==='temporal')return `<b class="t">TEMPORAL EDGE</b>\n\n<b>Worry A</b>\n${e(x.worry_a)}\n\n<b>Worry B</b>\n${e(x.worry_b)}\n\nScore: ${x.temporal_score} · Relation: ${e(x.relation)} · Direction: ${e(x.direction)}\nBridge: ${e(x.bridge_requirement)} · Similarity: ${x.similarity.toFixed(4)} · Confidence: ${x.confidence.toFixed(2)}\n\n<b>Shared context</b>\n${e(x.shared_context)}\n\n<b>Reason</b>\n${e(x.reason)}`;const q=x.generation_quality;return `<b class="c">COMPOSITION EDGE</b>\n\n<b>Worry A</b>\n${e(x.worry_a)}\n\n<b>Worry B</b>\n${e(x.worry_b)}\n\nScore: ${x.composition_score} · Interaction: ${e(x.interaction_type)}\nRedundancy: ${e(x.redundancy)} · Both needed: ${x.context_dependency.both_needed?'YES':'NO'}\nSimilarity: ${x.similarity.toFixed(4)} · Confidence: ${x.confidence.toFixed(2)}\n\n<b>Trigger</b>\n${e(x.trigger)}\n\n<b>Emergent worry</b>\n${e(x.emergent_worry)}\n\n<b>Context A trace</b> ${e(x.context_dependency.context_a_used)}\n<b>Context B trace</b> ${e(x.context_dependency.context_b_used)}\n\n<b>Generation quality</b>\nEmergence ${q.emergence} · Both-needed ${q.both_needed} · Non-recap ${q.non_recap}\nGroundedness ${q.groundedness} · Trigger centrality ${q.trigger_centrality} · Naturalness ${q.naturalness}\nRecap failure: ${q.recap_failure?'YES':'NO'} ${e(q.failure_reasons.join(', '))}\n\n<b>Reason</b>\n${e(x.reason)}`}function bindTips(el){el.querySelectorAll('[data-tip]').forEach(x=>{x.onmouseenter=()=>{tip.innerHTML=x.dataset.tip;tip.style.display='block'};x.onmousemove=ev=>{tip.style.left=Math.min(ev.clientX+16,innerWidth-tip.offsetWidth-12)+'px';tip.style.top=Math.min(ev.clientY+16,innerHeight-tip.offsetHeight-12)+'px'};x.onmouseleave=()=>tip.style.display='none'})}function graph(el,nodes,edges,cls){const axis=cls==='edge-t'?'temporal':'composition',w=el.clientWidth||1000,h=540,r=Math.min(w,h)*.38,pos=new Map(nodes.map((n,i)=>[n.node_id,{x:w/2+r*Math.cos(i*2*Math.PI/nodes.length),y:h/2+r*Math.sin(i*2*Math.PI/nodes.length)}]));el.innerHTML=edges.map(x=>{const a=pos.get(x.node_a),b=pos.get(x.node_b),coords=`x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}"`;return `<line class="${cls}" ${coords} stroke-width="${1+x.confidence*4}"/><line class="edge-hit" ${coords} data-tip="${e(tipText(x,axis))}"/>`}).join('')+nodes.map(n=>{const p=pos.get(n.node_id),text=`<b>NODE</b>\n${e(n.node_id)}\n\n${e(n.worry)}`;return `<circle class="node" cx="${p.x}" cy="${p.y}" r="8" data-tip="${e(text)}"/>`}).join('');bindTips(el)}function groups(el,gs,nm){el.innerHTML=gs.map(g=>`<div class="worry"><b>${e(g.group_id)}</b> <span class="badge">${g.group_size}</span>${g.node_ids.map(id=>`<p>${e(nm.get(id)?.worry)}</p>`).join('')}</div>`).join('')||'<span class="muted">없음</span>'}function render(){const p=$('#persona').value,n=D.nodes.filter(x=>x.persona_id===p),nm=new Map(n.map(x=>[x.node_id,x])),ps=D.pairs.filter(x=>x.persona_id===p),tj=D.temporal_judged.filter(x=>x.persona_id===p),cj=D.composition_judged.filter(x=>x.persona_id===p),te=D.temporal_accepted.filter(x=>x.persona_id===p),ce=D.composition_accepted.filter(x=>x.persona_id===p),s=D.statistics.persona[p];$('#summary').innerHTML='<div class="grid">'+Object.entries({Atomic:s.atomic_worries,Pairs:s.pair_count,'Temporal edges':s.temporal_accepted_edges,'Composition edges':s.composition_accepted_edges,'Temporal groups':s.temporal_group_count,'Composition groups':s.composition_group_count}).map(([k,v])=>`<div class="metric"><span class="muted">${k}</span><b>${v}</b></div>`).join('')+'</div>';$('#nodes').innerHTML=n.map(x=>`<div class="worry">${e(x.worry)}</div>`).join('');const wc=id=>e(nm.get(id)?.worry);tbl($('#pairs'),[['Worry A',r=>wc(r.node_a),'wc'],['Worry B',r=>wc(r.node_b),'wc'],['Similarity',r=>r.similarity.toFixed(4)]],ps);tbl($('#temporal'),[['Worry A',r=>wc(r.node_a),'wc'],['Worry B',r=>wc(r.node_b),'wc'],['Score',r=>r.temporal_score],['Relation',r=>e(r.relation)],['Direction',r=>e(r.direction)],['Bridge',r=>e(r.bridge_requirement)],['Confidence',r=>r.confidence.toFixed(2)],['Reason',r=>e(r.reason)]],tj);tbl($('#composition'),[['Worry A',r=>wc(r.node_a),'wc'],['Worry B',r=>wc(r.node_b),'wc'],['Score',r=>r.composition_score],['Interaction',r=>e(r.interaction_type)],['Redundancy',r=>e(r.redundancy)],['Both needed',r=>r.context_dependency.both_needed?'✓':'✕'],['Trigger',r=>e(r.trigger)],['Emergent worry',r=>e(r.emergent_worry)],['A trace',r=>e(r.context_dependency.context_a_used)],['B trace',r=>e(r.context_dependency.context_b_used)],['Emergence',r=>r.generation_quality.emergence],['Both-needed quality',r=>r.generation_quality.both_needed],['Non-recap',r=>r.generation_quality.non_recap],['Groundedness',r=>r.generation_quality.groundedness],['Trigger centrality',r=>r.generation_quality.trigger_centrality],['Naturalness',r=>r.generation_quality.naturalness],['Recap failure',r=>r.generation_quality.recap_failure?'⚑':''],['Confidence',r=>r.confidence.toFixed(2)]],cj);const tm=new Map(tj.map(x=>[[x.node_a,x.node_b].join('|'),x])),cm=new Map(cj.map(x=>[[x.node_a,x.node_b].join('|'),x])),q={Q1:0,Q2:0,Q3:0,Q4:0};for(const[k,t]of tm){if(!cm.has(k))continue;const c=cm.get(k),th=t.temporal_score===2,ch=c.composition_score===2;q[th?(ch?'Q2':'Q1'):(ch?'Q4':'Q3')]++}$('#quadrants').innerHTML=Object.entries(q).map(([k,v])=>`<div class="metric"><span>${k}</span><b>${v}</b></div>`).join('');graph($('#tg'),n,te,'edge-t');graph($('#cg'),n,ce,'edge-c');groups($('#tgroups'),D.groups.filter(x=>x.persona_id===p),nm);groups($('#cgroups'),D.composition_groups.filter(x=>x.persona_id===p),nm)}$('#persona').onchange=render;render();</script></body></html>'''
    atomic_text(path, template.replace("__DATA__", data))


def main() -> int:
    args = parse_args(); output = args.output_dir.resolve(); output.mkdir(parents=True, exist_ok=True)
    rows = read_jsonl(args.input.resolve()); nodes, selected = build_nodes(rows, args.num_personas)
    write_jsonl(output / "atomic_worries.jsonl", nodes); write_json(output / "selected_personas.json", selected)
    embed = (lambda texts: embed_sentence_transformers(texts, args.embedding_model)) if args.embedding_backend == "sentence-transformers" else (lambda texts: embed_ollama(texts, args.embedding_model, args.ollama_url))
    embeddings = embedding_cache(nodes, output / "embeddings_cache.jsonl", embed, args.resume, f"{args.embedding_backend}:{args.embedding_model}")
    pairs = pairwise(nodes, embeddings); write_jsonl(output / "pairwise_similarity.jsonl", pairs)
    candidates = candidate_edges(pairs, args.top_k, args.min_similarity)
    node_map = {node["node_id"]: node for node in nodes}
    for edge in candidates:
        edge["normalized_exact_duplicate"] = normalize_text(node_map[edge["node_a"]]["worry"]) == normalize_text(node_map[edge["node_b"]]["worry"])
    write_jsonl(output / "candidate_edges.jsonl", candidates)
    candidate_keys = {(x["node_a"], x["node_b"]) for x in candidates}
    generator = None if args.skip_llm_judge else OllamaTextGenerator({"name_or_path": args.judge_model, "ollama_url": args.ollama_url.rstrip("/") + "/api/generate", "timeout_seconds": 600, "enable_thinking": False})
    temporal_path = output / "temporal_judged_edges.jsonl"; composition_path = output / "composition_judged_edges.jsonl"
    temporal_cached = [r for r in read_jsonl(temporal_path) if r.get("judge_schema_version") == TEMPORAL_SCHEMA_VERSION] if temporal_path.exists() else []
    composition_cached = [r for r in read_jsonl(composition_path) if r.get("judge_schema_version") == COMPOSITION_SCHEMA_VERSION] if composition_path.exists() else []
    temporal_judged = temporal_cached if args.skip_llm_judge or args.axis == "composition" else judge_axis(candidates, nodes, temporal_path, generator, args.resume, "temporal")
    composition_judged = composition_cached if args.skip_llm_judge or args.axis == "temporal" else judge_axis(candidates, nodes, composition_path, generator, args.resume, "composition")
    temporal_judged = [x for x in temporal_judged if (x["node_a"], x["node_b"]) in candidate_keys]; composition_judged = [x for x in composition_judged if (x["node_a"], x["node_b"]) in candidate_keys]
    temporal_accepted = [e for e in temporal_judged if accept_temporal(e, args.judge_confidence_min)]
    composition_accepted = [e for e in composition_judged if accept_composition(e, args.judge_confidence_min)]
    write_json(output / "temporal_graphs.json", {"nodes": nodes, "edges": temporal_accepted}); write_json(output / "composition_graphs.json", {"nodes": nodes, "edges": composition_accepted})
    temporal_groups, temporal_ungrouped = make_groups(nodes, temporal_accepted, "temporal"); composition_groups, composition_ungrouped = make_groups(nodes, composition_accepted, "composition")
    write_json(output / "temporal_groups.json", {"groups": temporal_groups, "ungrouped_node_ids": temporal_ungrouped}); write_json(output / "composition_groups.json", {"groups": composition_groups, "ungrouped_node_ids": composition_ungrouped})
    temporal_map = {(e["node_a"], e["node_b"]): e for e in temporal_judged}; composition_map = {(e["node_a"], e["node_b"]): e for e in composition_judged}
    write_jsonl(output / "joint_pair_analysis.jsonl", ({**pair, "temporal": temporal_map.get((pair["node_a"], pair["node_b"])), "composition": composition_map.get((pair["node_a"], pair["node_b"]))} for pair in candidates))
    coherence_path = output / "group_coherence.jsonl"
    coherence = [] if args.skip_llm_judge or not temporal_groups else judge_coherence(temporal_groups, nodes, coherence_path, generator, args.resume)
    if args.skip_llm_judge and coherence_path.exists(): coherence = read_jsonl(coherence_path)
    stats = statistics_payload(nodes, pairs, candidates, temporal_judged, composition_judged, temporal_accepted, composition_accepted, temporal_groups, composition_groups, temporal_ungrouped, composition_ungrouped, coherence, selected)
    stats["configuration"] = {
        key: str(value) if isinstance(value, Path) else value
        for key, value in vars(args).items()
    } | {"input": str(args.input.resolve()), "output_dir": str(output)}
    write_json(output / "grouping_statistics.json", stats)
    write_json(output / "dual_axis_statistics.json", stats)
    with (output / "manual_review.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer=csv.writer(stream); writer.writerow(("persona_id","group_id","stage","item_id","human_pass","human_comment"))
    blinded, annotation_manifest = build_annotation_sample(pairs, nodes, temporal_judged, composition_judged, args.annotation_per_bin, args.annotation_seed)
    write_json(output / "annotation_sampling_manifest.json", annotation_manifest)
    render_annotation_html(output / "dual_axis_pair_annotation.html", blinded)
    dashboard = {"selected": selected, "nodes": nodes, "pairs": pairs, "candidates": candidates, "judged": temporal_judged, "accepted": temporal_accepted, "groups": temporal_groups, "ungrouped": temporal_ungrouped, "coherence": coherence, "temporal_judged": temporal_judged, "composition_judged": composition_judged, "temporal_accepted": temporal_accepted, "composition_accepted": composition_accepted, "composition_groups": composition_groups, "composition_ungrouped": composition_ungrouped, "statistics": stats}
    render_dual_axis_html(output / "dual_axis_review.html", dashboard)
    print(json.dumps(stats["overall"], ensure_ascii=False, indent=2)); print(f"[HTML] {output / 'dual_axis_review.html'}")
    return 0


if __name__ == "__main__": raise SystemExit(main())
