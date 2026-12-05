"""PC에서 실제 임베딩과 편지 수신자 선택을 시험하는 로컬 웹 화면."""
import argparse
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from wsgiref.simple_server import make_server

from server.api import Application, RelayServer, json_body
from server.mailbox import (ApiError, BUNDLE, DEFAULT_MATCH_THRESHOLD, MODEL, PROFILE_LIMIT,
                            TEXT_LIMIT, VECTOR, cosine_score, normalized, select_recipient)
from server.relay import desktop_request
from server.profile_evaluation.evaluate import read

ROOT = Path(__file__).parent
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/lab.js": ("lab.js", "text/javascript; charset=utf-8"),
    "/lab.css": ("lab.css", "text/css; charset=utf-8"),
    "/review": ("review.html", "text/html; charset=utf-8"),
    "/review.js": ("review.js", "text/javascript; charset=utf-8"),
}
USER_LIMIT = 16


def embed(texts):
    # 요약문과 새 편지 모두 앱의 query prefix와 번들 GGUF를 사용한다.
    data = {"model": BUNDLE["embedding_model"], "input": [BUNDLE["query_prefix"] + t for t in texts],
            "truncate": False, "options": {"num_ctx": 512}}
    url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/") + "/api/embed"
    req = Request(url, data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=120) as response:
            vectors = json.load(response)["embeddings"]
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise ValueError("unexpected embedding count")
        return {t: normalized(v) for t, v in zip(texts, vectors)}
    except HTTPError as exc:
        detail = exc.read().lower()
        if exc.code == 404:
            raise ApiError(503, "embedding_model_missing") from None
        if exc.code == 400 and (b"context" in detail or b"length" in detail):
            raise ApiError(400, "text_too_long") from None
        raise ApiError(503, "embedding_unavailable") from None
    except (OSError, URLError, ValueError, KeyError, TypeError, ApiError):
        raise ApiError(503, "embedding_unavailable") from None


def simulate(users, threshold, encoder=embed):
    if not isinstance(users, list) or not 2 <= len(users) <= USER_LIMIT:
        raise ApiError(400, "user_count")
    profiles, letters = {}, {}
    for user in users:
        if not isinstance(user, dict):
            raise ApiError(400, "invalid_user")
        name, worries, letter = user.get("name"), user.get("worries"), user.get("letter", "")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40 or name.strip() in profiles:
            raise ApiError(400, "user_name")
        if not isinstance(worries, list) or not all(isinstance(t, str) for t in worries):
            raise ApiError(400, "worries_required")
        # 오래된 순으로 입력받아 빈 줄을 뺀 최근 다섯 건만 수신 프로필에 사용한다.
        recent = [t.strip() for t in worries if t.strip()][-PROFILE_LIMIT:]
        if not recent:
            raise ApiError(400, "worries_required")
        if not isinstance(letter, str) or any(len(t) > TEXT_LIMIT for t in [*recent, letter.strip()]):
            raise ApiError(400, "text_too_long")
        profiles[name.strip()] = recent
        letters[name.strip()] = letter.strip() or recent[-1]

    texts = list(dict.fromkeys([t for history in profiles.values() for t in history] + list(letters.values())))
    vectors = encoder(texts)
    packed = {t: VECTOR.pack(*v) for t, v in vectors.items()}
    results = []
    for sender, letter in letters.items():
        candidates = []
        for owner, worries in profiles.items():
            if owner == sender:
                continue
            # 프로필의 최고 점수를 낸 고민도 함께 돌려줘 사람이 근거를 확인할 수 있게 한다.
            score, evidence = max(((cosine_score(vectors[letter], packed[t]), t) for t in worries),
                                  key=lambda pair: pair[0])
            candidates.append({"name": owner, "score": score, "worry": evidence})
        recipient = select_recipient(((c["name"], c["score"]) for c in candidates), threshold)
        candidates.sort(key=lambda c: c["score"], reverse=True)
        results.append({"sender": sender, "letter": letter, "recipient": recipient, "candidates": candidates})
    return results


class Lab(Application):
    def __init__(self, threshold):
        super().__init__(None)
        if not 0 <= threshold <= 1:
            raise ValueError("MATCH_THRESHOLD must be between 0 and 1")
        self.threshold = threshold

    def static_asset(self, env):
        if desktop_request(env) and env["PATH_INFO"] in ASSETS:
            filename, mime = ASSETS[env["PATH_INFO"]]
            return ROOT / filename, mime

    def dispatch(self, env):
        if not desktop_request(env):
            raise ApiError(403, "desktop_only")
        route = env["REQUEST_METHOD"], env["PATH_INFO"]
        if route == ("GET", "/review/data"):
            # 저장된 실험의 판정과 원문을 ID로 연결해 실험실 실행 기준이나 모델 상태와 무관하게 재현한다.
            fixture = read("cases.json")
            texts = {row[0]: row[-1] for row in fixture["queries"] + read("threshold_letters.json")}
            report = read("threshold_results.json")
            return {"threshold": report["selected_threshold"], "profiles": fixture["profiles"],
                    "letters": [dict(row, text=texts[row["id"]]) for row in report["letters"]]}
        if route == ("GET", "/settings"):
            return {"threshold": self.threshold, "profileLimit": PROFILE_LIMIT, "userLimit": USER_LIMIT,
                    "model": MODEL}
        if route == ("POST", "/match"):
            return {"results": simulate(json_body(env).get("users"), self.threshold)}
        raise ApiError(404, "route_not_found")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8090)
    args = parser.parse_args()
    app = Lab(float(os.getenv("MATCH_THRESHOLD", DEFAULT_MATCH_THRESHOLD)))
    with make_server("127.0.0.1", args.port, app, server_class=RelayServer) as httpd:
        print(f"매칭 실험실  http://127.0.0.1:{httpd.server_port}/", flush=True)
        httpd.serve_forever()
