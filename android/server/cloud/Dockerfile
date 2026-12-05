FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=8080 MAILBOX_DATA_DIR=/var/lib/comfortforu
WORKDIR /opt/comfortforu
COPY server/cloud/requirements.txt /tmp/cloud-requirements.txt
RUN pip install --no-cache-dir -r /tmp/cloud-requirements.txt \
    && groupadd --gid 10001 mailbox \
    && useradd --uid 10001 --gid mailbox --no-create-home mailbox \
    && install -d -m 0700 -o mailbox -g mailbox /var/lib/comfortforu
# 앱과 동일한 매칭 계약만 복사해 임베딩 모델과 개인 편지함이 이미지에 들어가지 않게 한다.
COPY app/src/main/assets/retrieval/embeddinggemma_android_q4_v1/manifest.json app/src/main/assets/retrieval/embeddinggemma_android_q4_v1/manifest.json
COPY app/src/main/assets/cove/1.webp app/src/main/assets/cove/1.webp
COPY server/__init__.py server/api.py server/mailbox.py server/relay.py ./server/
COPY server/moderation/__init__.py ./server/moderation/__init__.py
COPY server/web/ ./server/web/

USER mailbox
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ['PORT'] + '/healthz', timeout=3).close()"
ENTRYPOINT ["python", "-m", "server.api"]
CMD ["cloud"]
