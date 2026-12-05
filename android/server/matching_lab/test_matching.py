import gzip
import json
import unittest
from pathlib import Path

from server.mailbox import ApiError, DEFAULT_MATCH_THRESHOLD, normalized
from server.matching_lab.__main__ import simulate
from server.profile_evaluation.evaluate import THRESHOLD as ORIGINAL_EXPERIMENT_THRESHOLD

FIXTURES = Path(__file__).resolve().parents[1] / "profile_evaluation"


class MatchingLabTest(unittest.TestCase):
    def test_replays_selected_method_for_every_reference_letter(self):
        cases = json.loads((FIXTURES / "cases.json").read_bytes())
        saved = json.loads((FIXTURES / "matches.json").read_bytes())["개별 벡터"]
        with gzip.open(FIXTURES / "embeddings.json.gz", "rt") as file:
            vectors = {k: normalized(v) for k, v in json.load(file).items()}
        profiles = [{"name": name, "worries": history} for name, history in cases["profiles"].items()]
        queries = {row[0]: row[3] for row in cases["queries"]}
        for reference in saved:
            letter = queries[reference["id"]]
            # 실제 기기에서 저장한 벡터로 모든 후보 점수, 임계값 미달, 자기 자신 제외를 회귀 검증한다.
            users = [{"name": "발신", "worries": [letter]}, *profiles]
            result = simulate(users, ORIGINAL_EXPERIMENT_THRESHOLD, lambda _: vectors)[0]
            self.assertEqual(result["recipient"], reference["actual"])
            self.assertEqual(result["candidates"][0]["name"], reference["first"])
            self.assertEqual({c["name"]: round(c["score"], 6) for c in result["candidates"]},
                             reference["scores"])

    def test_latest_five_and_separate_letter(self):
        cases = json.loads((FIXTURES / "cases.json").read_bytes())
        history = cases["profiles"]["A"]
        removed = cases["profiles"]["B"][0]
        with gzip.open(FIXTURES / "embeddings.json.gz", "rt") as file:
            vectors = json.load(file)
        def encode(texts):
            return {t: normalized(vectors[t]) for t in texts}
        users = [{"name": "발신", "worries": [history[0]], "letter": removed},
                 {"name": "수신", "worries": [removed, *history]}]
        rows = simulate(users, 1, encode)
        self.assertIsNone(rows[0]["recipient"])
        self.assertIn(rows[0]["candidates"][0]["worry"], history)
        users[0]["letter"] = history[-1]
        self.assertEqual(simulate(users, 1, encode)[0]["recipient"], "수신")

    def test_ambiguous_names_and_empty_profiles(self):
        for bad in [{"name": " 가 ", "worries": ["고민"]}, {"name": "나", "worries": [" "]}]:
            with self.assertRaises(ApiError):
                simulate([{"name": "가", "worries": ["고민"]}, bad], DEFAULT_MATCH_THRESHOLD)
