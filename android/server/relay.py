import base64
import ipaddress
import re
import socket
import secrets
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

from .mailbox import MANIFEST, ApiError, Mailbox

WEB = Path(__file__).with_name("web")
ASSETS = {
    "/": (WEB / "index.html", "text/html; charset=utf-8"),
    "/mail.css": (WEB / "mail.css", "text/css"),
    "/mail.js": (WEB / "mail.js", "text/javascript"),
    "/coast.webp": (MANIFEST.parents[2] / "cove/1.webp", "image/webp"),
}


def desktop_request(env):
    # 웹 수신 권한은 실제 루프백 연결과 로컬 Host 양쪽을 확인한다.
    host = env.get("HTTP_HOST", "")
    return (env.get("REMOTE_ADDR") == "127.0.0.1"
            and re.fullmatch(r"(?:127\.0\.0\.1|localhost)(?::[0-9]+)?", host) is not None
            and env.get("HTTP_ORIGIN", "http://" + host) == "http://" + host)


class CloudRelayAccess:
    """TLS를 종료하는 프록시 뒤에서 운영자와 기기 등록 권한을 별도로 확인한다."""

    def __init__(self, origin, password, enrollment_token):
        url = urlsplit(origin)
        if (url.scheme != "https" or not url.hostname or url.username is not None
                or url.path not in {"", "/"} or url.query or url.fragment):
            raise ValueError("RELAY_PUBLIC_URL에는 공개 HTTPS 주소를 지정하세요.")
        if not password or not enrollment_token or password == enrollment_token:
            raise ValueError("RELAY_ADMIN_PASSWORD와 RELAY_ENROLLMENT_TOKEN에 서로 다른 비밀값을 지정하세요.")
        self.origin = origin.rstrip("/")
        self.admin = base64.b64encode(("relay:" + password).encode())
        self.enrollment = enrollment_token.encode()

    def authorize(self, env, *, desktop):
        scheme, _, value = env.get("HTTP_AUTHORIZATION", "").partition(" ")
        kind, secret = ("basic", self.admin) if desktop else ("bearer", self.enrollment)
        if scheme.lower() != kind or not secrets.compare_digest(value.encode(), secret):
            raise ApiError(401, "authentication_required")
        if desktop and env.get("HTTP_ORIGIN", self.origin) != self.origin:
            raise ApiError(403, "origin_not_allowed")


def phone_addresses(port):
    try:
        addresses = socket.getaddrinfo(socket.gethostname(), port, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        return []
    return sorted({f"http://{address[4][0]}:{port}" for address in addresses
                   if ipaddress.ip_address(address[4][0]).is_private
                   and not ipaddress.ip_address(address[4][0]).is_loopback})


class RelayMailbox(Mailbox):
    def __init__(self, path, moderate):
        super().__init__(path, moderate, 0)
        with closing(self.connect()) as db, db:
            # 같은 PC에서 서버를 다시 실행해도 미답장 편지의 수신자는 그대로다.
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS relay_desktop (id INTEGER PRIMARY KEY REFERENCES users(id))")
            row = db.execute("SELECT id FROM relay_desktop").fetchone()
            if row is None:
                self.desktop = db.execute("INSERT INTO users(token_hash) VALUES (?)", (secrets.token_bytes(32),)).lastrowid
                db.execute("INSERT INTO relay_desktop VALUES (?)", (self.desktop,))
            else:
                self.desktop = row["id"]

    def routing_data(self, data):
        # 테스트 릴레이는 모든 공개 편지를 PC 편지함으로 전달하므로 프로필도 임베딩도 필요 없다.
        return None, b"relay"

    def recipient(self, db, sender, query):
        return self.desktop
