import hashlib
import json
import math
import secrets
import sqlite3
import struct
from contextlib import closing
from pathlib import Path

from .moderation import ModerationUnavailable

# 앱의 검색 번들과 동일한 모델 버전과 차원을 써야 두 요약 벡터를 비교할 수 있다.
MANIFEST = Path(__file__).resolve().parents[1] / "app/src/main/assets/retrieval/embeddinggemma_android_q4_v1/manifest.json"
BUNDLE = json.loads(MANIFEST.read_text())
MODEL = BUNDLE["source_index_version"]
DIMENSION = BUNDLE["dimension"]
VECTOR = struct.Struct(f"<{DIMENSION}f")
FLOAT32_MAX = float.fromhex("0x1.fffffep127")
PROFILE_LIMIT = 5
TEXT_LIMIT = 4000
PAGE_SIZE = 50
# 100통의 합성 편지에서 오연결을 더 엄격히 평가한 결과를 기본 전달 기준으로 쓴다.
DEFAULT_MATCH_THRESHOLD = 0.61

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, token_hash BLOB NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS profiles (
    user_id INTEGER NOT NULL REFERENCES users(id), model TEXT NOT NULL, vector BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS profile_owner ON profiles(user_id);
CREATE TABLE IF NOT EXISTS letters (
    id TEXT PRIMARY KEY NOT NULL, sender INTEGER NOT NULL REFERENCES users(id),
    recipient INTEGER NOT NULL REFERENCES users(id), fingerprint BLOB NOT NULL,
    body TEXT NOT NULL, reply TEXT, CHECK(sender != recipient)
);
CREATE TABLE IF NOT EXISTS evaluations (
    letter_id TEXT NOT NULL REFERENCES letters(id), kind TEXT NOT NULL, scores TEXT NOT NULL,
    PRIMARY KEY(letter_id, kind)
);
CREATE INDEX IF NOT EXISTS sent_letters ON letters(sender);
CREATE INDEX IF NOT EXISTS received_letters ON letters(recipient);
"""


class ApiError(Exception):
    def __init__(self, status, code, evaluation=None):
        self.status = status
        self.code = code
        self.evaluation = evaluation
        super().__init__(code)


def normalized(vector):
    if not isinstance(vector, list) or len(vector) != DIMENSION:
        raise ApiError(400, "invalid_vector")
    if any(type(x) not in (int, float) or not -FLOAT32_MAX <= x <= FLOAT32_MAX for x in vector):
        raise ApiError(400, "invalid_vector")
    scale = max(map(abs, vector))
    if not scale:
        raise ApiError(400, "invalid_vector")
    scaled = [x / scale for x in vector]
    length = math.hypot(*scaled)
    return tuple(x / length for x in scaled)


def check_model(data):
    if data.get("model") != MODEL:
        raise ApiError(400, "unsupported_embedding_model")


def cosine_score(query, packed_vector):
    # 웹 실험과 편지 전달이 같은 float32 프로필로 동일한 점수를 계산한다.
    candidate = VECTOR.unpack(packed_vector)
    score = math.fsum(a * b for a, b in zip(query, candidate)) / math.hypot(*candidate)
    return 1.0 if math.isclose(score, 1.0, rel_tol=1e-14) else score


def select_recipient(scores, threshold):
    # 가장 비슷한 고민 한 건이 기준에 닿으면 연결하며, 동점이면 먼저 본 후보를 유지한다.
    owner, score = max(scores, key=lambda pair: pair[1], default=(None, -math.inf))
    return owner if score >= threshold else None


def message_body(data):
    body = data.get("text")
    if not isinstance(body, str) or not 0 < len(body.strip()) <= TEXT_LIMIT:
        raise ApiError(400, "invalid_text")
    try:
        body.encode("utf-8")
    except UnicodeEncodeError:
        raise ApiError(400, "invalid_text") from None
    return body.strip()


class Mailbox:
    def __init__(self, path, moderate, threshold):
        if not 0 <= threshold <= 1:
            raise ValueError("MATCH_THRESHOLD must be between 0 and 1")
        self.path = path
        self.moderate = moderate
        self.threshold = threshold
        with closing(self.connect()) as db:
            db.executescript(SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def issue_token(self):
        token = secrets.token_urlsafe(32)
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO users(token_hash) VALUES (?)",
                       (hashlib.sha256(token.encode()).digest(),))
        return token

    def authenticate(self, db, authorization):
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer" and token:
            row = db.execute("SELECT id FROM users WHERE token_hash=?",
                             (hashlib.sha256(token.encode()).digest(),)).fetchone()
            if row:
                return row["id"]
        raise ApiError(401, "authentication_required")

    def profile(self, db, user, data):
        # 앱이 보낸 최신 1~5통의 스냅샷으로 원자적으로 교체한다. 동의 철회 시 벡터도 삭제한다.
        vectors = []
        if data is not None:
            check_model(data)
            raw = data.get("vectors")
            if not isinstance(raw, list) or not 1 <= len(raw) <= PROFILE_LIMIT:
                raise ApiError(400, "invalid_profile_size")
            vectors = [VECTOR.pack(*normalized(v)) for v in raw]
        with db:
            db.execute("DELETE FROM profiles WHERE user_id=?", (user,))
            db.executemany("INSERT INTO profiles VALUES (?, ?, ?)",
                           ((user, MODEL, v) for v in vectors))
        return {"vector_count": len(vectors)}

    def check_content(self, kind, body, original=None):
        try:
            scores = self.moderate(kind, body, original)
        except ModerationUnavailable:
            raise ApiError(503, "moderation_unavailable") from None
        # 도움과 맥락은 작성자 피드백용이다. 두 점수가 유해성을 상쇄하거나 안전한 답장을 차단하지 않는다.
        harm = scores["harm"]["score"]
        if harm == 1:
            raise ApiError(422, "content_held", scores)
        if harm == 2:
            raise ApiError(422, "content_blocked", scores)
        return scores

    def delivery_result(self, db, letter_id, kind):
        row = db.execute("SELECT scores FROM evaluations WHERE letter_id=? AND kind=?", (letter_id, kind)).fetchone()
        result = {"id": letter_id, "status": "delivered" if kind == "letter" else "replied"}
        if row:  # 기존 데이터는 당시 평가 점수가 없다.
            result["evaluation"] = json.loads(row["scores"])
        return result

    def candidates(self, db, sender):
        # 동점일 때에는 프로필을 갱신한 시각과 무관하게 먼저 등록된 후보를 선택한다.
        return db.execute("SELECT user_id, vector FROM profiles WHERE user_id != ? AND model=? ORDER BY user_id",
                          (sender, MODEL))

    def recipient(self, db, sender, query):
        # 다섯 고민을 평균내면 소수 주제가 묻히므로, 단일 고민 중 최고 코사인 점수로 매칭한다.
        best_user = select_recipient(((row["user_id"], cosine_score(query, row["vector"]))
                                      for row in self.candidates(db, sender)), self.threshold)
        if best_user is None:
            raise ApiError(409, "no_match")
        return best_user

    def routing_data(self, data):
        check_model(data)
        vector = normalized(data.get("vector"))
        return vector, MODEL.encode() + VECTOR.pack(*vector)

    def send(self, db, user, letter_id, data):
        if data.get("share") is not True:
            raise ApiError(400, "sharing_consent_required")
        body = message_body(data)
        vector, prefix = self.routing_data(data)
        fingerprint = hashlib.sha256(prefix + body.encode()).digest()

        def already_sent():
            row = db.execute("SELECT sender, fingerprint FROM letters WHERE id=?", (letter_id,)).fetchone()
            if row and (row["sender"] != user or row["fingerprint"] != fingerprint):
                raise ApiError(409, "letter_id_conflict")
            return bool(row)

        if already_sent():
            return self.delivery_result(db, letter_id, "letter")
        scores = self.check_content("letter", body)
        # 검사 중에는 쓰기 잠금을 잡지 않는다. 전달 시점에 동의와 중복 여부를 다시 확인한다.
        with db:
            db.execute("BEGIN IMMEDIATE")
            if not already_sent():
                recipient = self.recipient(db, user, vector)
                db.execute("INSERT INTO letters(id,sender,recipient,fingerprint,body) VALUES (?,?,?,?,?)",
                           (letter_id, user, recipient, fingerprint, body))
                db.execute("INSERT INTO evaluations VALUES (?,?,?)", (letter_id, "letter", json.dumps(scores, ensure_ascii=False)))
        return self.delivery_result(db, letter_id, "letter")

    def reply(self, db, user, letter_id, data, *, preview=False):
        if "preview" in data:
            raise ApiError(400, "invalid_preview")
        body = message_body(data)

        def authorized_letter():
            row = db.execute("SELECT body, reply FROM letters WHERE id=? AND recipient=?",
                             (letter_id, user)).fetchone()
            if row is None:
                raise ApiError(404, "letter_not_found")
            if row["reply"] is not None and row["reply"] != body:
                raise ApiError(409, "already_replied")
            return row

        row = authorized_letter()
        if row["reply"] is not None:
            return self.delivery_result(db, letter_id, "reply")
        scores = self.check_content("reply", body, row["body"])
        if preview:
            return {"id": letter_id, "status": "preview", "evaluation": scores}
        with db:
            db.execute("BEGIN IMMEDIATE")
            if authorized_letter()["reply"] is None:
                db.execute("UPDATE letters SET reply=? WHERE id=? AND recipient=?", (body, letter_id, user))
                db.execute("INSERT INTO evaluations VALUES (?,?,?)", (letter_id, "reply", json.dumps(scores, ensure_ascii=False)))
        return self.delivery_result(db, letter_id, "reply")

    def inbox(self, db, user, before, include_evaluations=False):
        # 답장 본문과 평가를 같은 조회 스냅샷에서 읽어 전송 직후의 중간 상태가 노출되지 않게 한다.
        scores = """
            , (SELECT scores FROM evaluations WHERE letter_id = letters.id AND kind = 'letter') AS letter_evaluation
            , (SELECT scores FROM evaluations WHERE letter_id = letters.id AND kind = 'reply') AS reply_evaluation
        """ if include_evaluations else ""
        rows = db.execute(f"""
            SELECT rowid AS position, id, body AS text, reply,
                   CASE WHEN sender=? THEN 'sent' ELSE 'received' END AS direction
                   {scores}
            FROM letters WHERE (sender=? OR recipient=?) AND rowid < ?
            ORDER BY rowid DESC LIMIT ?
        """, (user, user, user, before, PAGE_SIZE + 1)).fetchall()
        items = []
        for row in rows[:PAGE_SIZE]:
            item = {k: row[k] for k in ("id", "direction", "text", "reply")}
            if include_evaluations:
                for key in ("letter_evaluation", "reply_evaluation"):
                    if row[key] is not None:
                        item[key] = json.loads(row[key])
            items.append(item)
        return {"letters": items, "next_before": rows[PAGE_SIZE - 1]["position"] if len(rows) > PAGE_SIZE else None}
