"""프로필 실험의 실측 임베딩으로 서버 매칭 결과를 다시 계산한다."""
import gzip
import json
import math
import re
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from server.mailbox import ApiError, MANIFEST, MODEL, Mailbox, VECTOR, normalized


ROOT = Path(__file__).parent
THRESHOLD = 0.75
BASE, PHONE, SERVER = "개별 벡터", "폰 요약", "서버 요약"


def read(name):
    return json.loads((ROOT / name).read_bytes())


def lines(text):
    # 생성 순서와 문구를 유지하고 모델이 붙인 항목 번호와 글머리표만 제거한다.
    return [re.sub(r"^\s*(?:\d+[.)]\s*|[-*•]\s+)", "", s).strip() for s in text.splitlines() if s.strip()]


def inputs():
    fixture = read("cases.json")
    phone = {k: lines(v) for k,v in read("device_profiles.json").items()}
    server = {k: lines(v) for k,v in read("server_profiles.json").items()}
    assert fixture["profiles"].keys() == phone.keys() == server.keys()
    variants = {BASE: fixture["profiles"], PHONE: {k:v[:2] for k,v in phone.items()},
                SERVER: {k:v[:2] for k,v in server.items()}}
    # 형식 위반의 영향을 보기 위해 API가 허용하는 최대 5행까지 쓰는 경우도 따로 기록한다.
    variants["폰 최대 5행"] = {k:v[:5] for k,v in phone.items()}
    variants["서버 최대 5행"] = {k:v[:5] for k,v in server.items()}
    return fixture, variants


def embedding_jobs():
    fixture, variants = inputs()
    texts = {s for group in variants.values() for records in group.values() for s in records}
    texts.update(q[3] for q in fixture["queries"])
    prefix = json.loads(MANIFEST.read_bytes())["query_prefix"]
    return [{"id":s,"text":prefix+s} for s in sorted(texts)]


def evaluate():
    fixture, variants = inputs()
    with gzip.open(ROOT/"embeddings.json.gz","rt",encoding="utf-8") as f:
        vectors = json.load(f)
    assert set(vectors) == {job["id"] for job in embedding_jobs()}
    results = {}
    for label, candidates in variants.items():
        with TemporaryDirectory() as td:
            box = Mailbox(Path(td)/"evaluation.sqlite", None, THRESHOLD)
            with closing(box.connect()) as db:
                # 각 방법에서 동일한 수신 후보를 등록하고, 후보와 별개인 발신자로 조회한다.
                ids = {}
                for key,records in candidates.items():
                    token=box.issue_token()
                    user=box.authenticate(db,"Bearer "+token)
                    ids[user]=key
                    box.profile(db,user,{"model":MODEL,"vectors":[vectors[s] for s in records]})
                sender=box.authenticate(db,"Bearer "+box.issue_token())
                rows=[]
                for qid,expected,group,text in fixture["queries"]:
                    query=normalized(vectors[text])
                    try:
                        actual=ids[box.recipient(db,sender,query)]
                    except ApiError as err:
                        if err.code!="no_match":raise
                        actual=None
                    best={}
                    for row in box.candidates(db,sender):
                        v=VECTOR.unpack(row["vector"])
                        score=math.fsum(a*b for a,b in zip(query,v))/math.hypot(*v)
                        key=ids[row["user_id"]]
                        best[key]=max(best.get(key,-math.inf),score)
                    order=sorted(best,key=best.get,reverse=True)
                    assert actual==(order[0] if best[order[0]]>=THRESHOLD else None)
                    rows.append(dict(id=qid,expected=expected,group=group,actual=actual,first=order[0],
                                     scores={k:round(best[k],6) for k in order}))
                results[label]=rows
    return results


if __name__=="__main__":
    results=evaluate()
    (ROOT/"matches.json").write_text(json.dumps(results,ensure_ascii=False,indent=2)+"\n")
    for label,rows in results.items():
        pos=[r for r in rows if r["expected"] is not None]
        neg=[r for r in rows if r["expected"] is None]
        print(label, "연결",sum(r["actual"]==r["expected"] for r in pos),"/",len(pos),
              "거절",sum(r["actual"] is None for r in neg),"/",len(neg),
              "1위",sum(r["first"]==r["expected"] for r in pos))
