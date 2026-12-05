import argparse
import json
import os
import re
import sqlite3
from contextlib import closing
from http import HTTPStatus
from pathlib import Path
from urllib.parse import parse_qs
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer, make_server

from .mailbox import DEFAULT_MATCH_THRESHOLD, ApiError, Mailbox
from .moderation import OllamaModerator
from .relay import ASSETS, CloudRelayAccess, RelayMailbox, desktop_request, phone_addresses

LETTER_PATH = re.compile(r"/v1/letters/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})(/reply)?")
MAX_REQUEST_BYTES = 256 * 1024
MAX_POSITION = (1 << 63) - 1


class RelayServer(ThreadingMixIn, WSGIServer):
    # 브라우저의 유휴 연결이나 유해성 검사 중에도 다른 기기의 조회를 처리한다.
    daemon_threads = True

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(15)
        return connection, address


def json_body(env):
    if env.get("CONTENT_TYPE", "").partition(";")[0].strip().lower() != "application/json":
        raise ApiError(415, "json_required")
    try:
        size = int(env.get("CONTENT_LENGTH") or 0)
        if not 0 < size <= MAX_REQUEST_BYTES:
            raise ApiError(413 if size > MAX_REQUEST_BYTES else 400, "invalid_body_size")
        data = json.loads(env["wsgi.input"].read(size).decode("utf-8"))
    except (ValueError, RecursionError):
        raise ApiError(400, "invalid_json") from None
    if not isinstance(data, dict):
        raise ApiError(400, "invalid_json")
    return data


class Application:
    def __init__(self, mailbox, cloud_relay=None):
        self.mailbox = mailbox
        self.cloud_relay = cloud_relay

    def desktop_allowed(self, env):
        if self.cloud_relay:
            self.cloud_relay.authorize(env, desktop=True)
            return True
        return desktop_request(env)

    def dispatch(self, env):
        path, method = env["PATH_INFO"], env["REQUEST_METHOD"]
        # 배포 플랫폼은 사용자 토큰이나 모델 호출 없이 저장소의 준비 상태를 확인한다.
        if (method, path) == ("GET", "/healthz"):
            try:
                with closing(self.mailbox.connect()) as db:
                    db.execute("SELECT 1 FROM users LIMIT 1").fetchone()
            except sqlite3.Error:
                raise ApiError(503, "storage_unavailable") from None
            return {"status": "ok"}
        relay = isinstance(self.mailbox, RelayMailbox)
        if relay and (method, path) == ("POST", "/relay/devices"):
            if self.cloud_relay:
                self.cloud_relay.authorize(env, desktop=False)
            json_body(env)
            return {"token": self.mailbox.issue_token()}
        with closing(self.mailbox.connect()) as db:
            desktop = relay and path.startswith("/desktop/")
            if desktop:
                if not self.desktop_allowed(env) or env.get("HTTP_X_RELAY_DESKTOP") != "1":
                    raise ApiError(403, "desktop_only")
                user = self.mailbox.desktop
                if path == "/desktop/address" and method == "GET":
                    if self.cloud_relay:
                        return {"addresses": [self.cloud_relay.origin], "mode": "cloud"}
                    return {"addresses": phone_addresses(int(env["SERVER_PORT"]))}
                path = "/v1/" + path.removeprefix("/desktop/")
                if not (path == "/v1/mailbox" and method == "GET" or path.endswith("/reply") and method == "PUT"
                        or path.endswith("/reply/evaluate") and method == "POST"):
                    raise ApiError(404, "route_not_found")
            else:
                user = self.mailbox.authenticate(db, env.get("HTTP_AUTHORIZATION", ""))
            if path == "/v1/me/profile" and not relay:
                if method == "PUT":
                    return self.mailbox.profile(db, user, json_body(env))
                if method == "DELETE":
                    return self.mailbox.profile(db, user, None)
            if path == "/v1/mailbox" and method == "GET":
                before = parse_qs(env.get("QUERY_STRING", ""), keep_blank_values=True).get("before", [str(MAX_POSITION)])[0]
                if not before.isascii() or not before.isdecimal() or len(before) > 19 or not 0 < int(before) <= MAX_POSITION:
                    raise ApiError(400, "invalid_cursor")
                return self.mailbox.inbox(db, user, int(before), include_evaluations=desktop)
            # 미리보기는 별도 경로를 써서 전송 경로로 잘못 처리될 수 없게 한다.
            if method == "POST" and path.endswith("/reply/evaluate"):
                draft = LETTER_PATH.fullmatch(path.removesuffix("/evaluate"))
                if draft:
                    return self.mailbox.reply(db, user, draft[1], json_body(env), preview=True)
            letter = LETTER_PATH.fullmatch(path)
            if letter and method == "PUT":
                action = self.mailbox.reply if letter[2] else self.mailbox.send
                return action(db, user, letter[1], json_body(env))
            raise ApiError(404, "route_not_found")

    def static_asset(self, env):
        if (isinstance(self.mailbox, RelayMailbox) and env["PATH_INFO"] in ASSETS
                and self.desktop_allowed(env)):
            return ASSETS[env["PATH_INFO"]]

    def __call__(self, env, start_response):
        try:
            asset = self.static_asset(env) if env["REQUEST_METHOD"] == "GET" else None
            if asset:
                path, mime = asset
                body = path.read_bytes()
                start_response("200 OK", [("Content-Type", mime), ("Content-Length", str(len(body))),
                    ("Cache-Control", "no-cache"), ("Referrer-Policy", "no-referrer"),
                    ("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")])
                return [body]
            result = self.dispatch(env)
            status = HTTPStatus.OK
        except ApiError as exc:
            status, result = HTTPStatus(exc.status), {"error": exc.code}
            if exc.evaluation is not None:
                result["evaluation"] = exc.evaluation
        except sqlite3.OperationalError as exc:
            if getattr(exc, "sqlite_errorname", "") not in {"SQLITE_BUSY", "SQLITE_LOCKED"}:
                raise
            status, result = HTTPStatus.SERVICE_UNAVAILABLE, {"error": "database_busy"}
        body = json.dumps(result, ensure_ascii=False).encode()
        headers = [("Content-Type", "application/json; charset=utf-8"),
                   ("Content-Length", str(len(body))), ("Cache-Control", "no-store")]
        if status == HTTPStatus.UNAUTHORIZED:
            operator = self.cloud_relay and (env["PATH_INFO"] in ASSETS or env["PATH_INFO"].startswith("/desktop/"))
            headers.append(("WWW-Authenticate", 'Basic realm="Comfortforu relay", charset="UTF-8"' if operator else "Bearer"))
        start_response(f"{status.value} {status.phrase}", headers)
        return [body]


def make_mailbox(command, db_path=None):
    mode = os.getenv("MAILBOX_MODE", "matching") if command in {"cloud", "issue-token"} else "matching"
    if mode not in {"matching", "relay"}:
        raise ValueError("MAILBOX_MODE는 matching 또는 relay여야 합니다.")
    relay = command == "relay" or mode == "relay"
    # 토큰 발급과 클라우드 API가 같은 볼륨을 사용한다. 로컬 릴레이는 별도 편지함을 유지한다.
    if db_path is None:
        directory = Path(os.getenv("MAILBOX_DATA_DIR", Path(__file__).parent / ".local"))
        default = directory / ("relay.sqlite3" if relay else "mailbox.sqlite3")
        db_path = default if command == "relay" else Path(os.getenv("MAILBOX_DB") or default)
    model = os.getenv("MODERATION_MODEL")
    if command == "cloud" and not (model and model.strip()):
        raise ValueError("클라우드 판정 모델을 MODERATION_MODEL로 지정하세요.")
    timeout = int(os.getenv("MODERATION_TIMEOUT_SECONDS", "60"))
    options = {}
    if "MODERATION_NUM_CTX" in os.environ:
        options["num_ctx"] = int(os.environ["MODERATION_NUM_CTX"])
        if options["num_ctx"] <= 512:
            raise ValueError("MODERATION_NUM_CTX는 출력 예산 512보다 커야 합니다.")
    if timeout <= 0:
        raise ValueError("MODERATION_TIMEOUT_SECONDS는 양수여야 합니다.")
    moderator = OllamaModerator(model, os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"), timeout=timeout,
                                reply_stance=os.getenv("REPLY_STANCE_TRIAL") == "1", options=options)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if relay:
        return RelayMailbox(db_path, moderator)
    return Mailbox(db_path, moderator, float(os.getenv("MATCH_THRESHOLD", DEFAULT_MATCH_THRESHOLD)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["serve", "issue-token", "relay", "cloud"])
    parser.add_argument("--db", type=Path)
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    os.umask(0o077)
    mailbox = make_mailbox(args.command, args.db)
    if args.command == "issue-token":
        print(mailbox.issue_token())
        return
    if args.command == "cloud":
        # 외부 트래픽은 WSGI 서버로 받고, 로컬 개발 명령에는 추가 의존성을 요구하지 않는다.
        from waitress import serve
        port = args.port if args.port is not None else int(os.getenv("PORT", "8080"))
        access = None
        if isinstance(mailbox, RelayMailbox):
            access = CloudRelayAccess(os.getenv("RELAY_PUBLIC_URL", ""), os.getenv("RELAY_ADMIN_PASSWORD", ""),
                                      os.getenv("RELAY_ENROLLMENT_TOKEN", ""))
        serve(Application(mailbox, access), host="0.0.0.0", port=port, max_request_body_size=MAX_REQUEST_BYTES)
        return
    relay = args.command == "relay"
    port = args.port if args.port is not None else 8080
    with make_server("0.0.0.0" if relay else "127.0.0.1", port, Application(mailbox),
                     server_class=RelayServer if relay else WSGIServer) as httpd:
        print(f"Serving on http://127.0.0.1:{httpd.server_port}", flush=True)
        if relay:
            print("Android:", ", ".join(phone_addresses(httpd.server_port)) or f"http://<PC Wi-Fi IPv4>:{httpd.server_port}", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
