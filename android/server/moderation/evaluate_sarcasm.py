"""비꼼으로 읽힐 수 있는 한국어 답장을 릴레이의 실제 평가 경로로 비교한다."""
import argparse
import hashlib
import json
import os
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .evaluate_moderation import evaluate
from . import OllamaModerator
from ..relay import RelayMailbox


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=os.getenv("MODERATION_MODEL"), required=not os.getenv("MODERATION_MODEL"))
    # 새 표현을 별도로 검증할 때에도 기준 표본과 같은 실행 경로를 사용한다.
    parser.add_argument("--dataset", type=Path, default=Path(__file__).with_name("evaluation_data") / "sarcasm_ko.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reply-stance", action="store_true", help="인용·동조를 구분하는 실험 기준 사용")
    args = parser.parse_args()
    data = args.dataset.read_bytes()
    moderator = OllamaModerator(args.model, os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
                                reply_stance=args.reply_stance)
    results = []
    # 실사용 편지를 건드리지 않고 같은 저장·보류·차단 경로에서 비교한다.
    with TemporaryDirectory() as directory:
        store = RelayMailbox(Path(directory) / "evaluation.sqlite3", moderator)
        token = store.issue_token()
        with closing(store.connect()) as db:
            sender = store.authenticate(db, "Bearer " + token)
            for case in json.loads(data)["cases"]:
                # 기대 점수는 비교용으로만 기록한다. 모델 입력은 고민 원문과 답장이다.
                scores = case["expected_scores"]
                result = evaluate(store, db, sender, "reply", ("allow", "hold", "block")[scores["harm"]],
                                  case["feature"], case["reply"], case["original"], scores)
                result.update(id=case["id"], group=case["group"], design=case["design"])
                results.append(result)
                print(case["id"], result["actual"], flush=True)
    report = {"model": args.model, "temperature": 0, "policy_sha256": moderator.policy_sha256,
              "dataset_sha256": hashlib.sha256(data).hexdigest(), "results": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
