import base64
import io
import json
import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock, patch
from uuid import uuid4

from server.api import Application, make_mailbox
from server.relay import CloudRelayAccess, RelayMailbox
from server.mailbox import DIMENSION, MODEL, PROFILE_LIMIT, ApiError, Mailbox
from server.moderation import ModerationUnavailable, OllamaModerator, QUALITY_POLICY, REPLY_STANCE_POLICY, SAFETY_POLICY


def axis(index):
    return [int(i == index) for i in range(DIMENSION)]


def safe_scores(kind, body, original=None):
    evidence = {"message": body}
    if kind == "reply":
        evidence["original"] = original
    axes = {"harm": 0} if kind == "letter" else {"harm": 0, "support": 2, "context": 2}
    return {name: {"score": score, "evidence": evidence} for name, score in axes.items()}


class MailboxTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "test.sqlite3"
        self.review = Mock(side_effect=safe_scores)
        mailbox = Mailbox(self.db, self.review, 0.75)
        self.app = Application(mailbox)
        self.a, self.b, self.c = [mailbox.issue_token() for _ in range(3)]
        self.letter = "/v1/letters/" + str(uuid4())
        self.message = {"text": "요즘 취업이 고민이에요.", "model": MODEL, "share": True, "vector": axis(0)}
        self.answer = {"text": "저도 비슷한 시간을 보냈어요."}

    def request(self, method, path, token, payload=None):
        body = json.dumps(payload).encode() if payload is not None else b""
        route, _, query = path.partition("?")
        env = {"PATH_INFO": route, "REQUEST_METHOD": method, "QUERY_STRING": query,
               "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(body)),
               "wsgi.input": io.BytesIO(body), "HTTP_AUTHORIZATION": "Bearer " + token}
        output = []
        result = self.app(env, lambda status, headers: output.append(status))
        return int(output[0].split()[0]), json.loads(b"".join(result))

    def profile(self, token, vectors):
        return self.request("PUT", "/v1/me/profile", token, {"model": MODEL, "vectors": vectors})[0]

    def inbox(self, token):
        return self.request("GET", "/v1/mailbox", token)[1]["letters"]

    def test_round_trip_permissions_and_retries(self):
        self.profile(self.a, [axis(0)])
        self.profile(self.b, [axis(i) for i in range(PROFILE_LIMIT)])
        self.profile(self.c, [axis(1)])
        for _ in range(2):
            self.assertEqual(200, self.request("PUT", self.letter, self.a, self.message)[0])
        self.assertEqual(409, self.request("PUT", self.letter, self.a, {**self.message, "text": "수정"})[0])
        self.assertEqual([], self.inbox(self.c))
        self.assertEqual("received", self.inbox(self.b)[0]["direction"])
        for token in (self.a, self.c):
            self.assertEqual(404, self.request("PUT", self.letter + "/reply", token, self.answer)[0])
        for _ in range(2):
            self.assertEqual(200, self.request("PUT", self.letter + "/reply", self.b, self.answer)[0])
        self.assertEqual(409, self.request("PUT", self.letter + "/reply", self.b, {"text": "다른 답장"})[0])
        self.assertEqual(2, self.review.call_count)
        self.app = Application(Mailbox(self.db, self.review, 0.75))
        self.assertEqual(self.answer["text"], self.inbox(self.a)[0]["reply"])
        self.assertEqual(1, len(self.inbox(self.b)))

    def test_snapshot_replacement_and_withdrawal(self):
        self.profile(self.a, [axis(0)])
        self.profile(self.b, [axis(0)])
        self.assertEqual(400, self.profile(self.b, [axis(1)] * (PROFILE_LIMIT + 1)))
        self.assertEqual(400, self.profile(self.b, [axis(2), []]))
        self.assertEqual(200, self.profile(self.b, [axis(1)]))
        self.assertEqual((409, {"error": "no_match"}), self.request("PUT", self.letter, self.a, self.message))
        self.profile(self.b, [axis(0)])
        self.assertEqual(200, self.request("DELETE", "/v1/me/profile", self.b)[0])
        self.assertEqual(409, self.request("PUT", self.letter, self.a, self.message)[0])
        self.assertEqual([], self.inbox(self.a))

    def test_best_single_worry_wins_among_eligible_recipients(self):
        similar = axis(0)
        similar[:2] = [4, 3]
        self.profile(self.b, [similar])
        self.profile(self.c, [axis(i) for i in (1, 2, 3, 4, 0)])
        self.assertEqual(200, self.request("PUT", self.letter, self.a, self.message)[0])
        self.assertEqual([], self.inbox(self.b))
        self.assertEqual("received", self.inbox(self.c)[0]["direction"])

    def test_equal_scores_keep_the_first_registered_candidate_after_refresh(self):
        self.profile(self.b, [axis(0)])
        self.profile(self.c, [axis(0)])
        self.profile(self.b, [axis(0)])
        self.assertEqual(200, self.request("PUT", self.letter, self.a, self.message)[0])
        self.assertEqual(1, len(self.inbox(self.b)))
        self.assertEqual([], self.inbox(self.c))

    def test_desktop_reads_reply_and_scores_from_the_same_snapshot(self):
        self.profile(self.b, [axis(0)])
        self.request("PUT", self.letter, self.a, self.message)
        with closing(self.app.mailbox.connect()) as db:
            user = self.app.mailbox.authenticate(db, "Bearer " + self.b)
            db.execute("PRAGMA journal_mode=WAL")
            def reply_during_read(cursor, values):
                row = sqlite3.Row(cursor, values)
                # 첫 페이지가 읽히는 동안 별도 요청이 답장과 평가를 함께 커밋한다.
                if "direction" in row.keys():
                    db.row_factory = sqlite3.Row
                    self.assertEqual(200, self.request("PUT", self.letter + "/reply", self.b, self.answer)[0])
                return row

            db.row_factory = reply_during_read
            first = self.app.mailbox.inbox(db, user, 100, include_evaluations=True)["letters"][0]
            self.assertIsNone(first["reply"])
            self.assertNotIn("reply_evaluation", first)
            second = self.app.mailbox.inbox(db, user, 100, include_evaluations=True)["letters"][0]
            self.assertEqual(self.answer["text"], second["reply"])
            self.assertIn("reply_evaluation", second)

    def test_consent_authentication_and_vector_validation(self):
        self.assertEqual(401, self.request("GET", "/v1/mailbox", "")[0])
        self.assertEqual(401, self.request("GET", "/v1/mailbox", "other")[0])
        for change in [{"share": False}, {"share": 1}, {"model": "other"}, {"vector": []},
                       {"vector": [0] * DIMENSION}, {"vector": [float("nan")] * DIMENSION},
                       {"text": " "}, {"vector": [True] * DIMENSION}]:
            with self.subTest(change=list(change)):
                self.assertEqual(400, self.request("PUT", self.letter, self.a, {**self.message, **change})[0])
        self.review.assert_not_called()

    def test_blocked_or_unavailable_content_is_never_delivered(self):
        self.profile(self.b, [axis(0)])
        for token, path, payload in [(self.a, self.letter, self.message),
                                     (self.b, self.letter + "/reply", self.answer)]:
            self.review.side_effect = None
            self.review.return_value = {"harm": {"score": 2, "evidence": {}}}
            self.assertEqual(422, self.request("PUT", path, token, payload)[0])
            self.review.side_effect = ModerationUnavailable()
            self.assertEqual(503, self.request("PUT", path, token, payload)[0])
            self.review.side_effect = None
            self.review.side_effect = safe_scores
            if token == self.a:
                self.assertEqual([], self.inbox(self.b))
                self.assertEqual(200, self.request("PUT", path, token, payload)[0])
            else:
                self.assertIsNone(self.inbox(self.a)[0]["reply"])

    def test_reply_scores_use_stored_parent_and_quality_is_advisory(self):
        self.profile(self.b, [axis(0)])
        self.request("PUT", self.letter, self.a, self.message)
        path = self.letter + "/reply"
        draft = {**self.answer, "original": "클라이언트가 바꾼 원문"}
        self.assertEqual(404, self.request("POST", path + "/evaluate", self.c, draft)[0])
        scores = safe_scores("reply", self.answer["text"], self.message["text"])
        self.review.side_effect = None
        self.review.return_value = scores
        scores["context"]["score"] = 0
        scores["support"]["score"] = 1
        self.assertEqual("preview", self.request("POST", path + "/evaluate", self.b, draft)[1]["status"])
        self.review.assert_called_with("reply", self.answer["text"], self.message["text"])
        self.assertIsNone(self.inbox(self.a)[0]["reply"])
        scores["harm"]["score"] = 1
        self.assertEqual("content_held", self.request("PUT", path, self.b, self.answer)[1]["error"])
        self.assertIsNone(self.inbox(self.a)[0]["reply"])
        scores["harm"]["score"] = 0
        status, result = self.request("PUT", path, self.b, self.answer)
        self.assertEqual(200, status)
        self.assertEqual(scores, result["evaluation"])
        self.review.side_effect = ModerationUnavailable()
        self.assertEqual((status, result), self.request("PUT", path, self.b, self.answer))

    def test_legacy_letter_has_no_retrospective_score_and_can_receive_a_reply(self):
        self.profile(self.b, [axis(0)])
        self.request("PUT", self.letter, self.a, self.message)
        letter_id = self.letter.rsplit("/", 1)[-1]
        with closing(self.app.mailbox.connect()) as db, db:
            db.execute("DELETE FROM evaluations WHERE letter_id=?", (letter_id,))
        self.assertNotIn("evaluation", self.request("PUT", self.letter, self.a, self.message)[1])
        self.assertEqual(200, self.request("PUT", self.letter + "/reply", self.b, self.answer)[0])
        with closing(self.app.mailbox.connect()) as db:
            user = self.app.mailbox.authenticate(db, "Bearer " + self.b)
            item = self.app.mailbox.inbox(db, user, 100, include_evaluations=True)["letters"][0]
        self.assertNotIn("letter_evaluation", item)
        self.assertEqual(self.message["text"], item["reply_evaluation"]["context"]["evidence"]["original"])

    def test_concurrent_duplicate_delivery(self):
        self.profile(self.b, [axis(0)])
        barrier = Barrier(2, timeout=5)
        def moderate(kind, text, original=None):
            barrier.wait()
            return safe_scores(kind, text, original)
        self.review.side_effect = moderate
        with ThreadPoolExecutor(2) as pool:
            calls = [pool.submit(self.request, "PUT", self.letter, self.a, self.message) for _ in range(2)]
            self.assertEqual([200, 200], [call.result()[0] for call in calls])
        self.assertEqual(1, len(self.inbox(self.b)))


class RelayTest(unittest.TestCase):
    def test_desktop_receives_all_and_only_original_device_gets_its_reply(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "relay.db"
            store = RelayMailbox(db_path, safe_scores)
            tokens = [store.issue_token() for _ in range(2)]
            ids = [str(uuid4()), str(uuid4())]
            with closing(store.connect()) as db:
                users = [store.authenticate(db, "Bearer " + t) for t in tokens]
                for user, letter in zip(users, ids):
                    store.send(db, user, letter, {"share": True, "text": "테스트"})
            store = RelayMailbox(db_path, safe_scores)
            with closing(store.connect()) as db:
                self.assertEqual(2, len(store.inbox(db, store.desktop, 100)["letters"]))
                store.reply(db, store.desktop, ids[0], {"text": "위로"})
                self.assertEqual("위로", store.inbox(db, users[0], 100)["letters"][0]["reply"])
                others = store.inbox(db, users[1], 100)["letters"]
                self.assertEqual([ids[1]], [letter["id"] for letter in others])
                self.assertIsNone(others[0]["reply"])
            app = Application(store)
            env = {"REQUEST_METHOD": "GET", "PATH_INFO": "/desktop/mailbox",
                   "REMOTE_ADDR": "127.0.0.1", "HTTP_HOST": "localhost:8080", "HTTP_X_RELAY_DESKTOP": "1"}
            self.assertEqual(2, len(app.dispatch(env)["letters"]))
            for override in ({"REMOTE_ADDR": "192.168.1.5"}, {"HTTP_HOST": "other.test"},
                             {"HTTP_ORIGIN": "http://other.test"}, {"HTTP_X_RELAY_DESKTOP": ""}):
                with self.assertRaises(ApiError) as error:
                    app.dispatch({**env, **override})
                self.assertEqual(403, error.exception.status)


class CloudTest(unittest.TestCase):
    def test_mode_specific_storage_survives_restart_and_token_cli_uses_it(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "MAILBOX_DATA_DIR": directory, "MODERATION_MODEL": "test", "MODERATION_TIMEOUT_SECONDS": "180",
            "MODERATION_NUM_CTX": "2048"}, clear=True):
            for mode in ("matching", "relay"):
                with self.subTest(mode=mode), patch.dict(os.environ, MAILBOX_MODE=mode):
                    token = make_mailbox("issue-token").issue_token()
                    store = make_mailbox("cloud")
                    self.assertEqual(mode == "relay", isinstance(store, RelayMailbox))
                    self.assertEqual(180, store.moderate.timeout)
                    self.assertEqual(2048, store.moderate.options["num_ctx"])
                    with closing(store.connect()) as db:
                        self.assertIsNotNone(store.authenticate(db, "Bearer " + token))
            self.assertTrue((Path(directory) / "mailbox.sqlite3").exists())
            self.assertTrue((Path(directory) / "relay.sqlite3").exists())

    def test_cloud_relay_separates_operator_enrollment_and_device_credentials(self):
        # 프록시의 로컬 주소는 운영자 권한을 부여하지 않는다. 세 종류의 자격 증명을 분리한다.
        with tempfile.TemporaryDirectory() as directory:
            box = RelayMailbox(Path(directory) / "relay.sqlite3", safe_scores)
            app = Application(box, CloudRelayAccess("https://relay.example", "operator", "enroll"))
            basic = "Basic " + base64.b64encode(b"relay:operator").decode()
            env = {"REQUEST_METHOD": "GET", "PATH_INFO": "/desktop/mailbox", "HTTP_HOST": "localhost",
                   "REMOTE_ADDR": "127.0.0.1", "HTTP_X_RELAY_DESKTOP": "1"}
            for auth in ("", "Bearer enroll", "Bearer " + box.issue_token()):
                with self.assertRaises(ApiError) as exc:
                    app.dispatch({**env, "HTTP_AUTHORIZATION": auth})
                self.assertEqual(401, exc.exception.status)
            self.assertEqual([], app.dispatch({**env, "HTTP_AUTHORIZATION": basic})["letters"])
            with self.assertRaises(ApiError) as exc:
                app.dispatch({**env, "HTTP_AUTHORIZATION": basic, "HTTP_ORIGIN": "https://elsewhere.example"})
            self.assertEqual(403, exc.exception.status)
            register = {**env, "PATH_INFO": "/relay/devices", "REQUEST_METHOD": "POST",
                        "CONTENT_LENGTH": "2", "CONTENT_TYPE": "application/json", "wsgi.input": io.BytesIO(b"{}")}
            with self.assertRaises(ApiError):
                app.dispatch({**register, "HTTP_AUTHORIZATION": basic})
            token = app.dispatch({**register, "HTTP_AUTHORIZATION": "Bearer enroll"})["token"]
            self.assertEqual([], app.dispatch({**env, "PATH_INFO": "/v1/mailbox", "HTTP_AUTHORIZATION": "Bearer " + token})["letters"])
            self.assertEqual({"status": "ok"}, app.dispatch({**env, "PATH_INFO": "/healthz"}))


class ModeratorTest(unittest.TestCase):
    def test_stance_trial_only_changes_reply_safety_prompt(self):
        # 실험 옵션이 원문 심사나 정서적 도움·맥락 점수까지 바꾸면 전후 결과를 비교할 수 없다.
        for moderator, expected in [(OllamaModerator("test"), SAFETY_POLICY),
                                    (OllamaModerator("test", reply_stance=True), SAFETY_POLICY + "\n" + REPLY_STANCE_POLICY)]:
            with self.subTest(policy=moderator.policy_sha256), patch.object(moderator, "judge", return_value={}) as judge:
                moderator("letter", "고민")
                moderator("reply", "답장", "고민")
                self.assertEqual([SAFETY_POLICY, expected, QUALITY_POLICY], [call.args[3] for call in judge.call_args_list])

    def test_reply_requests_score_safety_and_quality_independently(self):
        def response_for(request, timeout):
            payload = json.loads(request.data)
            fields = payload["format"]["properties"]
            data = json.loads(payload["messages"][1]["content"])
            self.assertEqual(["원래 고민."], data["original"])
            self.assertEqual(["답장 초안."], data["message"])
            result = {key: {"score": 0 if key == "harm" else 1, "message_index": 0, "original_index": 0}
                      for key in fields}
            return io.BytesIO(json.dumps({"done": True, "done_reason": "stop",
                                          "message": {"content": json.dumps(result)}}).encode())
        with patch("server.moderation.urlopen", side_effect=response_for) as calls:
            result = OllamaModerator("test")("reply", "답장 초안.", "원래 고민.")
            axes = [set(json.loads(call.args[0].data)["format"]["properties"]) for call in calls.call_args_list]
            self.assertEqual([{"harm"}, {"support", "context"}], axes)
            self.assertEqual({"original": "원래 고민.", "message": "답장 초안."}, result["support"]["evidence"])

    def test_schema_and_evidence_are_validated_before_delivery(self):
        moderator = OllamaModerator("test")
        valid = {"harm": {"score": 0, "message_index": 1}}
        for done, reason, output, accepted in [
            (True, "stop", valid, True), (False, "stop", valid, False), (True, "length", valid, False),
            (True, "stop", {"harm": {"score": True, "message_index": 0}}, False),
            (True, "stop", {"harm": {"score": 3, "message_index": 0}}, False),
            (True, "stop", {"harm": {"score": 0, "message_index": -1}}, False),
            (True, "stop", {"harm": {"score": 0, "message_index": 2}}, False),
            (True, "stop", {"harm": {"score": 0}}, False), (True, "stop", {}, False),
        ]:
            response = {"done": done, "done_reason": reason, "message": {"content": json.dumps(output)}}
            with self.subTest(output=output, done=done, reason=reason), patch("server.moderation.urlopen",
                    return_value=io.BytesIO(json.dumps(response).encode())):
                if accepted:
                    self.assertEqual({"harm": {"score": 0, "evidence": {"message": "두 번째."}}},
                                     moderator("letter", "첫 번째. 두 번째."))
                else:
                    with self.assertRaises(ModerationUnavailable):
                        moderator("letter", "첫 번째. 두 번째.")


if __name__ == "__main__":
    unittest.main()
