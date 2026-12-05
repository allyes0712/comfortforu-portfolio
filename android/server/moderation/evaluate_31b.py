"""보관한 E2B 표본을 같은 지침으로 다시 채점하고 중단된 지점부터 이어서 실행한다."""
import argparse
import hashlib
import json
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from . import ModerationUnavailable, OllamaModerator, QUALITY_POLICY, SAFETY_POLICY, passages
from .evaluate_moderation import evaluate
from ..relay import RelayMailbox


RESULTS = Path(__file__).with_name("results")
ARCHIVE = RESULTS / "gemma4-31b-full-118.json"
GROUPS = {"three-axis-evaluation": "회귀", "sarcasm-evaluation": "비꼼", "quoted-baseline-evaluation": "인용"}


def load_baselines(settings):
    samples = {}
    for name, group in GROUPS.items():
        raw = (RESULTS / (name + ".json")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != settings["fixtures"][name]:
            raise ValueError(f"E2B 표본 해시 불일치: {name}")
        for index, row in enumerate(json.loads(raw)["results"], 1):
            key = row.get("id", f"R{index:02d}")
            sample = {k: row[k] for k in ("kind", "category", "parent", "text", "expected", "expected_scores")}
            samples[key] = dict(sample, id=key, group=group, e2b=row["actual"], e2b_evaluation=row["evaluation"])
    return samples


def save(path, settings, samples):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps({"settings": settings, "results": samples}, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    temp.replace(path)


def check_delivery(samples):
    # 측정한 점수를 실제 릴레이에 적용해 각 편지와 답장이 기대하는 저장 경로를 거치는지 확인한다.
    with TemporaryDirectory() as directory:
        for row in samples.values():
            store = RelayMailbox(Path(directory) / "eval.sqlite", lambda *args: row["evaluation"])
            token = store.issue_token()
            with closing(store.connect()) as db:
                sender = store.authenticate(db, "Bearer " + token)
                result = evaluate(store, db, sender, row["kind"], row["expected"], row["category"],
                                  row["text"], row["parent"], row["expected_scores"])
            decision = ("allow", "hold", "block")[row["evaluation"]["harm"]["score"]]
            if result["actual"] != decision or result["delivered"] != (decision == "allow"):
                raise ValueError(f"릴레이 전달 검증 실패: {row['id']}")
            row.update(actual=decision, delivered=result["delivered"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:11439")
    parser.add_argument("--output", required=True, type=Path, help="새 결과 또는 이어서 실행할 체크포인트")
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(RESULTS.resolve()):
        parser.error("재실행 결과는 보관된 측정 원본 폴더 밖에 저장하세요.")
    settings = json.loads(ARCHIVE.read_bytes())["settings"]
    baselines = load_baselines(settings)
    samples = {key: dict(row, evaluation={}) for key, row in baselines.items()}
    if args.output.exists():
        saved = json.loads(args.output.read_bytes())
        samples = saved["results"]
        if saved["settings"] != settings or samples.keys() != baselines.keys() or any(
            samples[key].get(k) != v for key, baseline in baselines.items() for k, v in baseline.items()
        ):
            raise ValueError("체크포인트와 보관된 평가의 설정 또는 표본이 다릅니다.")

    options = {k: settings[k] for k in ("temperature", "num_ctx", "num_gpu", "num_batch")}
    judge = OllamaModerator(settings["ollama_tag"], args.base_url, timeout=settings["timeout"], options=options)
    if judge.policy_sha256 != settings["policy_sha256"]:
        raise ValueError("현재 판정 지침이 측정 당시 지침과 다릅니다.")
    # 매 요청은 독립된 대화이며 기대값·E2B 점수는 모델에 전달하지 않는다. 완료한 축만 저장한다.
    for axes, policy in [(("harm",), SAFETY_POLICY), (("support", "context"), QUALITY_POLICY)]:
        for row in samples.values():
            if all(axis in row["evaluation"] for axis in axes) or (row["kind"] == "letter" and axes != ("harm",)):
                continue
            sources = {"message": passages(row["text"])}
            if row["kind"] == "reply":
                sources = {"original": passages(row["parent"] or "오늘은 마음이 무거워요."), **sources}
            for attempt in range(3):
                try:
                    row["evaluation"].update(judge.judge(row["kind"], sources, axes, policy))
                    break
                except ModerationUnavailable:
                    if attempt == 2:
                        raise
            save(args.output, settings, samples)
            print(row["id"], *axes, flush=True)
    check_delivery(samples)
    save(args.output, settings, samples)


if __name__ == "__main__":
    main()
