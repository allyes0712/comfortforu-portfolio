import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))
sys.path.insert(0, str(AI_ROOT / "future_worry" / "temporal_grouping"))

from run_temporal_similarity_grouping import (
    accept_composition, accept_temporal, axis_prompt, build_annotation_sample, build_nodes, candidate_edges, coherence_prompt,
    cosine, edge_prompt, embedding_cache, make_groups, pairwise,
    parse_composition_judgment, parse_edge_judgment, render_annotation_html,
    render_dual_axis_html, render_html,
)


class SemanticGroupingTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"sample_id": "a", "persona_id": "p1", "worry": "직장을 옮길지 고민", "target_situation": "SECRET_A", "emotion_primary": "SECRET_E"},
            {"sample_id": "b", "persona_id": "p1", "worry": "지원서를 냈다", "target_situation": "SECRET_B"},
            {"sample_id": "c", "persona_id": "p1", "worry": "면접 결과가 걱정", "target_situation": "SECRET_C"},
            {"sample_id": "d", "persona_id": "p2", "worry": "다른 사람 고민", "target_situation": "SECRET_D"},
        ]

    def test_embedding_and_prompts_receive_only_worry_text(self):
        nodes, _ = build_nodes(self.rows, 2)
        seen = []
        with patch("run_temporal_similarity_grouping.write_jsonl"):
            embedding_cache(nodes, Path("not-created-cache.jsonl"), lambda texts: seen.extend(texts) or [[1, i + 1] for i in range(len(texts))], False)
        self.assertEqual(seen, [row["worry"] for row in self.rows])
        prompt = edge_prompt(nodes[0], nodes[1]) + coherence_prompt({"node_ids": [nodes[0]["node_id"], nodes[1]["node_id"]]}, {n["node_id"]: n for n in nodes})
        self.assertNotIn("SECRET_", prompt)
        self.assertIn('"temporal_score"', prompt)
        self.assertIn("bridge_requirement", prompt)
        generated_c_prompt = (AI_ROOT / "future_worry/context_composition_generation/context_judge_prompt.md").read_text(encoding="utf-8")
        self.assertIn("{context_a}", generated_c_prompt)
        self.assertIn("{context_b}", generated_c_prompt)
        self.assertIn("{trigger}", generated_c_prompt)
        self.assertIn("{current_worry}", generated_c_prompt)
        self.assertIn('"joint_dependency"', generated_c_prompt)
        self.assertIn('"recap_failure"', generated_c_prompt)

    def test_embedding_cache_records_model_identity(self):
        nodes, _ = build_nodes(self.rows[:1], 1)
        written = []
        with patch("run_temporal_similarity_grouping.write_jsonl", side_effect=lambda path, rows: written.extend(rows)):
            embedding_cache(nodes, Path("cache.jsonl"), lambda texts: [[1, 0]], False, "ollama:qwen3-embedding:8b")
        self.assertEqual(written[0]["embedding_cache_identity"], "ollama:qwen3-embedding:8b")

    def test_pairwise_never_crosses_personas_and_cosine_is_correct(self):
        nodes, _ = build_nodes(self.rows, 2)
        vectors = {nodes[0]["node_id"]: [1, 0], nodes[1]["node_id"]: [1, 0], nodes[2]["node_id"]: [0, 1], nodes[3]["node_id"]: [1, 1]}
        pairs = pairwise(nodes, vectors)
        self.assertEqual(len(pairs), 3)
        self.assertTrue(all(pair["persona_id"] == "p1" for pair in pairs))
        self.assertAlmostEqual(cosine([1, 0], [1, 0]), 1)
        self.assertAlmostEqual(cosine([1, 0], [0, 1]), 0)

    def test_top_k_is_deterministic_symmetric_union(self):
        pairs = [
            {"persona_id": "p", "node_a": "a", "node_b": "b", "similarity": .9},
            {"persona_id": "p", "node_a": "a", "node_b": "c", "similarity": .8},
            {"persona_id": "p", "node_a": "b", "node_b": "c", "similarity": .7},
        ]
        first = candidate_edges(pairs, 1, None)
        self.assertEqual(first, candidate_edges(list(reversed(pairs)), 1, None))
        self.assertEqual({(x["node_a"], x["node_b"]) for x in first}, {("a", "b"), ("a", "c")})

    def test_groups_have_valid_unique_nodes_and_allow_ungrouped(self):
        nodes, _ = build_nodes(self.rows, 2)
        edge = {"persona_id": "p1", "node_a": nodes[0]["node_id"], "node_b": nodes[1]["node_id"], "similarity": .8, "confidence": .9}
        groups, ungrouped = make_groups(nodes, [edge])
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["group_size"], 2)
        self.assertEqual(set(ungrouped), {nodes[2]["node_id"], nodes[3]["node_id"]})
        self.assertEqual(len(groups[0]["node_ids"]), len(set(groups[0]["node_ids"])))

    def test_html_is_standalone_and_contains_all_personas(self):
        payload = {"selected": ["p1", "p2"], "nodes": [], "pairs": [], "candidates": [], "judged": [], "accepted": [], "groups": [], "ungrouped": [], "coherence": [], "statistics": {"input_complete_10x13": False, "persona": {"p1": {}, "p2": {}}}}
        captured = {}
        with patch("run_temporal_similarity_grouping.atomic_text", side_effect=lambda path, text: captured.update(text=text)):
            render_html(Path("review.html"), payload)
        text = captured["text"]
        self.assertIn("p1", text); self.assertIn("p2", text); self.assertNotIn("https://", text); self.assertIn("Pairwise similarity", text)

    def test_v2_judge_schema_and_blinded_annotation_html(self):
        judgment = parse_edge_judgment(json.dumps({"temporal_score": 2, "relation": "PROGRESSION", "direction": "A_TO_B", "shared_context": "지원", "bridge_requirement": "LOW", "contradiction": False, "confidence": .9, "reason": "자연스러운 진행"}))
        composition = parse_composition_judgment(json.dumps({"composition_score": 2, "interaction_type": "GOAL_CONFLICT", "shared_anchor": "지원", "redundancy": "LOW", "bridge_requirement": "LOW", "contradiction": False, "emergent_worry_possible": True, "trigger": "새로운 제안을 받음", "emergent_worry": "어느 쪽을 선택해야 할지 고민돼요.", "context_dependency": {"context_a_used": "현재 직장을 옮기려는 고민", "context_b_used": "이미 지원한 상태", "both_needed": True}, "generation_quality": {"emergence": 2, "both_needed": 2, "non_recap": 2, "groundedness": 2, "trigger_centrality": 2, "naturalness": 2, "recap_failure": False, "failure_reasons": []}, "confidence": .9, "reason": "상호작용"}))
        self.assertEqual(judgment["temporal_score"], 2)
        self.assertEqual(composition["composition_score"], 2)
        self.assertEqual(composition["trigger"], "새로운 제안을 받음")
        self.assertTrue(composition["context_dependency"]["both_needed"])
        self.assertEqual(composition["generation_quality"]["non_recap"], 2)
        self.assertFalse(composition["generation_quality"]["recap_failure"])
        self.assertTrue(accept_temporal(judgment, 0.0))
        self.assertTrue(accept_composition(composition, 0.0))
        nodes, _ = build_nodes(self.rows, 2)
        vectors = {nodes[0]["node_id"]: [1, 0], nodes[1]["node_id"]: [1, .1], nodes[2]["node_id"]: [0, 1], nodes[3]["node_id"]: [1, 1]}
        pairs = pairwise(nodes, vectors)
        judged = [{**pairs[0], **judgment}]
        blinded, manifest = build_annotation_sample(pairs, nodes, judged, [{**pairs[0], **composition}], per_bin=1, seed=3407)
        self.assertTrue(blinded)
        self.assertNotIn("similarity", json.dumps(blinded))
        self.assertNotIn("judge", json.dumps(blinded))
        self.assertIn("embedding_similarity", manifest[0])
        captured = {}
        with patch("run_temporal_similarity_grouping.atomic_text", side_effect=lambda path, text: captured.update(text=text)):
            render_annotation_html(Path("annotation.html"), blinded)
        rendered = captured["text"]
        self.assertIn("Temporal Continuity", rendered); self.assertIn("Context Composability", rendered)
        self.assertNotIn("embedding_similarity", rendered)
        self.assertNotIn('id="relation"', rendered)
        self.assertNotIn('id="comment"', rendered)

    def test_annotation_is_40_pairs_with_four_judge_yes_and_no_per_bin(self):
        nodes, pairs, judged = [], [], []
        for index in range(50):
            a, b = f"a{index}", f"b{index}"
            nodes.extend([{"node_id": a, "persona_id": "p", "worry": f"A {index}"}, {"node_id": b, "persona_id": "p", "worry": f"B {index}"}])
            pair = {"persona_id": "p", "node_a": a, "node_b": b, "similarity": index / 50}
            pairs.append(pair)
            judged.append({**pair, "temporal_score": 2 if index % 2 == 0 else 0})
        blinded, manifest = build_annotation_sample(pairs, nodes, judged, per_bin=8, seed=3407)
        self.assertEqual(len(blinded), 40)
        for label in ("LOW", "MID_LOW", "MID", "MID_HIGH", "HIGH"):
            rows = [row for row in manifest if row["similarity_bin"] == label]
            self.assertEqual(len(rows), 8)
            self.assertEqual(sum(row["temporal_judge"]["temporal_score"] == 2 for row in rows), 4)

    def test_dual_axis_dashboard_contains_both_independent_views(self):
        stats = {"input_complete_10x13": False, "persona": {"p1": {"atomic_worries": 0, "pair_count": 0, "temporal_accepted_edges": 0, "composition_accepted_edges": 0, "temporal_group_count": 0, "composition_group_count": 0}}}
        payload = {"selected": ["p1"], "nodes": [], "pairs": [], "temporal_judged": [], "composition_judged": [], "temporal_accepted": [], "composition_accepted": [], "groups": [], "composition_groups": [], "statistics": stats}
        captured = {}
        with patch("run_temporal_similarity_grouping.atomic_text", side_effect=lambda path, text: captured.update(text=text)):
            render_dual_axis_html(Path("dual.html"), payload)
        self.assertIn("Temporal Continuity", captured["text"])
        self.assertIn("Context Composability", captured["text"])
        self.assertIn("graphTip", captured["text"])
        self.assertIn("edge-hit", captured["text"])


if __name__ == "__main__": unittest.main()
