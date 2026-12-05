"""기기에서 저장한 벡터로 최근 고민 5건 방식의 전달 기준을 선택하고 검증한다."""
import gzip
import json
from fractions import Fraction

from server.mailbox import VECTOR, cosine_score, normalized, select_recipient
from .evaluate import ROOT, read

THRESHOLDS = [i / 100 for i in range(60, 76)]


def score_letters():
    fixture = read("cases.json")
    extra = read("threshold_letters.json")
    # 이미 살펴본 기존 20통은 선정용에만 포함한다. 새 편지의 라벨·분할은 기기 측정 전에 고정했다.
    letters = [(qid, owner, kind, "calibration", text) for qid, owner, kind, text in fixture["queries"]] + extra
    assert len({row[0] for row in letters}) == len({row[-1] for row in letters}) == len(letters) == 100
    with gzip.open(ROOT / "embeddings.json.gz", "rt") as f:
        vectors = json.load(f)
    with gzip.open(ROOT / "threshold_embeddings.json.gz", "rt") as f:
        new_vectors = json.load(f)
    assert set(new_vectors) == {r[-1] for r in extra} and not vectors.keys() & new_vectors.keys()
    vectors.update(new_vectors)
    profiles = {key: [VECTOR.pack(*normalized(vectors[t])) for t in history]
                for key, history in fixture["profiles"].items()}
    rows = []
    for qid, expected, kind, split, text in letters:
        assert expected is None or expected in profiles
        assert split in {"calibration", "holdout"}
        query = normalized(vectors[text])
        scores, best_index = {}, {}
        for owner, history in profiles.items():
            # 검토 화면에서 최고 점수의 출처를 열 수 있도록 원래 고민의 위치를 함께 저장한다.
            best_index[owner], scores[owner] = max(enumerate(cosine_score(query, v) for v in history),
                                                   key=lambda pair: pair[1])
        rows.append(dict(id=qid, expected=expected, kind=kind, split=split, scores=scores, best_index=best_index))
    return rows


def metrics(rows, threshold):
    correct = wrong = unrelated = missed = withheld = 0
    for row in rows:
        actual = select_recipient(row["scores"].items(), threshold)
        if row["expected"] is None:
            unrelated += actual is not None
            withheld += actual is None
        elif actual == row["expected"]:
            correct += 1
        elif actual is None:
            missed += 1
        else:
            wrong += 1
    # 잘못된 상대에게 보내면 오발송 1건이며 동시에 올바른 연결 기회 1건을 놓친다.
    fp, fn = wrong + unrelated, wrong + missed
    denom = 5 * correct + 4 * fp + fn
    f_half = Fraction(5 * correct, denom) if denom else Fraction(0)
    return dict(correct=correct, wrong_recipient=wrong, missed=missed, unrelated_sent=unrelated,
                unrelated_withheld=withheld), f_half


def evaluate():
    rows = score_letters()
    calibration = [r for r in rows if r["split"] == "calibration"]
    holdout = [r for r in rows if r["split"] == "holdout"]
    assert (len(calibration), len(holdout)) == (68, 32)
    # 선정 표본의 F0.5를 최대화하고 동점이면 높은 기준을 택한다. 검증 결과는 선택에 사용하지 않는다.
    threshold = max(THRESHOLDS, key=lambda t: (metrics(calibration, t)[1], t))
    summary = {}
    for label, group in [("calibration", calibration), ("holdout", holdout), ("all", rows)]:
        summary[label] = {}
        for t in THRESHOLDS:
            counts, f_half = metrics(group, t)
            summary[label][f"{t:.2f}"] = dict(**counts, f_half=round(float(f_half), 6))
    for r in rows:
        r["selected"] = select_recipient(r["scores"].items(), threshold)
    return dict(selected_threshold=threshold, summary=summary, letters=rows)


if __name__ == "__main__":
    result = evaluate()
    (ROOT / "threshold_results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print("선택한 기준", result["selected_threshold"])
    for name, group in result["summary"].items():
        print(name, group[f"{result['selected_threshold']:.2f}"])
