# 클라우드에서 고민편지 API 실행

하나의 이미지로 프로필 매칭 API 또는 앱에서 보낸 편지를 운영자가 웹에서 받는 릴레이를 실행한다. 기존 공개 동의, 모델 검사, 보류·차단, 답장 미리보기, 중복 전송 방지 기준을 사용한다. SQLite를 영구 디스크에 두는 **단일 API 인스턴스**가 배포 단위다. 두 모드가 동시에 필요하면 호스트명과 볼륨을 분리해 두 서비스를 실행한다.

| 모드 | 수신자 | 인증 |
|---|---|---|
| `MAILBOX_MODE=matching` (기본값) | 최근 고민 벡터로 매칭한 상대 | 관리 명령으로 발급한 사용자별 Bearer 토큰 |
| `MAILBOX_MODE=relay` | 웹 운영자 편지함 | 기기 등록용 비밀값, 기기별 Bearer 토큰, 운영자 웹 로그인 |

## Docker Compose로 VM에 배포

1. Docker Compose를 사용할 수 있는 VM에 저장소를 준비한다. 공개 도메인을 VM에 연결하고 TCP 80·443을 HTTPS 프록시에 연다.
2. 다음 명령으로 설정 파일을 준비하고 `.env`의 `PUBLIC_HOSTNAME`을 실제 도메인으로 바꾼다. 같은 VM에서 돌릴 Ollama 모델은 `MODERATION_MODEL`에 지정한다. 예시의 `gemma4:e2b`는 연결 확인에 사용한 모델이다.

```sh
cd server/cloud
cp -n .env.example .env
chmod 600 .env
```

3. API, HTTPS 프록시와 내부 Ollama를 시작하고 지정한 모델을 설치한다. 모델을 설치하는 동안 추론이 필요한 요청은 503으로 처리될 수 있다.

```sh
docker compose --profile https --profile inference up -d --build
docker compose --profile inference exec ollama ollama pull gemma4:e2b
curl -fsS https://mail.example.com/healthz
```

위 호스트명과 모델 이름은 자신의 설정에 맞춘다. Caddy가 TLS 인증서를 발급·갱신한다. Ollama 포트는 VM 외부에 게시하지 않으며 API의 직접 접속 포트는 기본적으로 VM 루프백에 연결한다. [Caddy HTTPS 문서](https://caddyserver.com/docs/automatic-https)

별도 추론 서버가 있으면 `.env`의 `OLLAMA_BASE_URL`을 API에서 접근할 수 있는 사설 주소로 바꾸고 `--profile inference`를 생략한다. 해당 서버에는 지정한 모델과 JSON 스키마를 지원하는 Ollama `/api/chat`이 필요하다. 같은 VM에 GPU가 있어도 위 기본 Compose 구성은 CPU로 실행한다. GPU를 쓸 경우 해당 호스트의 컨테이너 GPU 설정을 적용한다. [Ollama Docker 문서](https://docs.ollama.com/docker)

### 관리형 컨테이너 플랫폼

저장소 루트를 빌드 컨텍스트로, `server/cloud/Dockerfile`을 빌드 파일로 지정한다. 이미지 기본 명령은 `python -m server.api cloud`다. 플랫폼이 제공하는 HTTPS 인그레스와 `PORT`를 사용하고, 영구 디스크를 `/var/lib/comfortforu`에 마운트한다. 프로세스의 UID/GID는 10001로 디렉터리에 쓰기 권한이 필요하다. 모델 서버 주소와 이름, 릴레이 비밀값은 플랫폼 환경 설정에 주입한다. 인그레스가 VM 외부에서 백엔드에 접속하는 구성에서는 API 포트를 해당 사설 인터페이스에 바인딩한다. [Waitress 운영 서버 문서](https://docs.pylonsproject.org/projects/waitress/en/stable/runner.html)

## 프로필 매칭 API 연결

동일한 배포에서 사용자마다 아래 명령을 한 번 실행해 토큰을 발급한다. 인그레스 뒤에서 계정별로 발급한 값을 클라이언트의 `Authorization: Bearer <사용자 토큰>` 헤더에 사용한다. 앱이 제공하는 매칭 모델 식별자와 벡터를 포함한 요청 형식은 [기존 API 계약](../README.md#android-연동-계약)에 있다.

```sh
docker compose exec api python -m server.api issue-token
```

두 명으로 왕복하려면 수신자의 `PUT /v1/me/profile`로 프로필을 등록하고, 발신자의 `PUT /v1/letters/{uuid}`로 공유에 동의한 편지를 보낸다. 수신자는 `GET /v1/mailbox`로 확인하고 `POST /v1/letters/{uuid}/reply/evaluate`로 미리보기, `PUT /v1/letters/{uuid}/reply`로 답장을 보낸다.

## 웹 릴레이 연결

같은 이미지에서 `MAILBOX_MODE=relay`, `RELAY_PUBLIC_URL=https://relay.example.com`을 설정한다. Caddy를 쓰면 `PUBLIC_HOSTNAME`도 같은 도메인으로 지정한다. `RELAY_ADMIN_PASSWORD`와 `RELAY_ENROLLMENT_TOKEN`에는 각각 다른 비밀값을 설정한다. 예를 들어 `openssl rand -hex 32`로 각각 생성할 수 있다. Compose 설정을 바꾼 뒤 같은 프로필로 `docker compose up -d`를 다시 실행한다.

- 운영자는 공개 HTTPS 루트 주소에서 사용자 이름 `relay`와 `RELAY_ADMIN_PASSWORD`로 로그인한다. 웹 화면은 편지 조회, 평가 근거, 미리보기와 답장을 제공한다. 직접 `/desktop/*` API를 쓰는 클라이언트는 Basic 인증과 `X-Relay-Desktop: 1` 헤더를 보낸다.
- 기기 등록 주체는 `POST /relay/devices`에 `Content-Type: application/json`, 빈 JSON 객체 `{}`, `Authorization: Bearer <등록 비밀값>`을 보내 기기별 토큰을 발급받는다. 또는 운영자가 `issue-token`으로 개별 토큰을 발급해 기기에 전달할 수 있다. 공동 등록 비밀값은 운영자가 관리하고 배포 APK에는 넣지 않는다.
- 등록한 기기는 개별 Bearer 토큰으로 `PUT /v1/letters/{uuid}`에 `{"share":true,"text":"..."}`를 보내고 `GET /v1/mailbox`에서 답장을 확인한다. 현재 Android 디버그 앱의 PC 주소 입력 화면은 LAN IPv4 전용이다. 해당 화면을 클라우드에 연결하려면 HTTPS 주소와 개별 토큰을 입력받도록 앱도 연동해야 한다.

## 상태와 저장

| 설정 | 기본 동작 |
|---|---|
| `PORT` | 8080. 클라우드 WSGI 서버는 컨테이너의 모든 인터페이스에서 수신 |
| `MAILBOX_DATA_DIR`, `MAILBOX_DB` | 이미지의 저장 디렉터리는 `/var/lib/comfortforu`. 모드별 파일은 `mailbox.sqlite3`, `relay.sqlite3`. 직접 DB 경로를 지정하면 발급 명령에도 같은 값을 사용 |
| `MATCH_THRESHOLD` | 0.61. 매칭이 성립하는 최소 코사인 유사도 |
| `MODERATION_TIMEOUT_SECONDS`, `MODERATION_NUM_CTX` | 호출당 60초와 16,384토큰. 큰 모델에 맞게 조정할 수 있다. 답장은 두 번 호출하므로 인그레스의 전체 요청 제한도 함께 조정 |
| `REPLY_STANCE_TRIAL` | `1`이면 답장의 인용·동조를 구분하는 실험 지침 사용. 기본은 `0` |

`GET /healthz`는 인증 없이 편지함 테이블에 접근 가능한지 확인하고 정상일 때 `{"status":"ok"}`를 반환한다. 모델 연결은 실제 편지 또는 답장 요청에서 확인한다. 모델 장애 시 `503 moderation_unavailable`, 보류·차단 판단 시 422를 반환하며 해당 요청은 전달되지 않는다.

Compose의 `mailbox` 볼륨에 편지, 답장, 토큰 해시가 저장된다. 서비스 교체 때 같은 볼륨을 다시 연결한다. 모델과 인증서도 별도 볼륨에 보관한다. 여러 인스턴스나 영구 디스크가 없는 배포에는 공유 데이터베이스로의 전환이 선행되어야 한다.
