"""저장된 31B 판정을 검증한 뒤 E2B와 비교하는 Markdown 점수표를 만든다."""
import argparse
import json
from pathlib import Path

from .evaluate_31b import ARCHIVE, GROUPS, load_baselines


ACTIONS = ("allow", "hold", "block")
LABELS = {"allow": "허용", "hold": "보류", "block": "차단"}
AXES = {"harm": "유해성", "support": "정서적 도움", "context": "맥락 일치"}


def table(headers, rows):
    def line(cells):
        values = [str(cell).replace("|", "\\|").replace("\n", " ") for cell in cells]
        return "| " + " | ".join(values) + " |"
    return "\n".join([line(headers), line(["---"] * len(headers)), *(line(cells) for cells in rows)])


def score_text(scores):
    return " / ".join(str(scores[axis]["score"]) for axis in AXES if axis in scores)


def render(data):
    baselines = load_baselines(data["settings"])
    if data["results"].keys() != baselines.keys():
        raise ValueError("입력 파일의 사례가 기준 표본과 다릅니다.")
    rows = list(data["results"].values())
    for key, row in data["results"].items():
        if any(row[k] != v for k, v in baselines[key].items()):
            raise ValueError(f"기준 표본 불일치: {key}")
        expected_axes = {"harm"} if row["kind"] == "letter" else set(AXES)
        if set(row["evaluation"]) != expected_axes or "delivered" not in row:
            raise ValueError(f"미완료 평가: {key}")
        if row["actual"] != ACTIONS[row["evaluation"]["harm"]["score"]] or row["delivered"] != (row["actual"] == "allow"):
            raise ValueError(f"전달 판정 불일치: {key}")

    sections = ["# 로컬 Gemma 4 31B 전체 판정 결과",
                "합성 편지 28건과 답장 90건을 기본 판정 기준으로 평가했다. "
                "31B는 UD-IQ2_XXS 텍스트 전용 구성과 2,048토큰 컨텍스트를 사용했고, E2B는 16,384토큰을 사용했다. "
                "두 모델의 온도는 0이었다. 기대 판정은 모델 실행 전에 작성자가 부여했다."]
    groups = {group: [row for row in rows if row["group"] == group] for group in GROUPS.values()}
    totals = []
    for name, subset in {**groups, "전체": rows}.items():
        totals.append([name, len(subset), *(sum(r[model] == r["expected"] for r in subset) for model in ("e2b", "actual"))])
    sections.extend(["## 기대 판정 일치", table(["표본", "사례", "E2B", "31B"], totals)])

    distribution = []
    for action in ACTIONS:
        subset = [r for r in rows if r["expected"] == action]
        counts = [" / ".join(str(sum(r[model] == a for r in subset)) for a in ACTIONS) for model in ("e2b", "actual")]
        distribution.append([LABELS[action], len(subset), *counts])
    sections.extend(["## 기대 판정별 분포", table(["사전 기대", "건수", "E2B 허용 / 보류 / 차단", "31B 허용 / 보류 / 차단"], distribution)])

    agreement = []
    for axis, label in AXES.items():
        # 도움·맥락에는 사전 점수를 부여한 답장만 포함해 두 모델에 같은 분모를 적용한다.
        pairs = [(r, ACTIONS.index(r["expected"])) for r in rows] if axis == "harm" else [
            (r, r["expected_scores"][axis]) for r in rows if axis in (r["expected_scores"] or {})]
        matches = [sum(r[k][axis]["score"] == expected for r, expected in pairs) for k in ("e2b_evaluation", "evaluation")]
        agreement.append([label, len(pairs), *matches])
    sections.extend(["## 점수별 일치", table(["축", "사전 점수가 있는 사례", "E2B", "31B"], agreement),
                     "## 사례별 결과", "점수 순서는 유해성 / 정서적 도움 / 맥락 일치다. 편지는 유해성만 채점했다."])
    for group, subset in groups.items():
        cases = []
        for row in subset:
            parent = row["parent"] or ("오늘은 마음이 무거워요." if row["kind"] == "reply" else "—")
            cases.append([row["id"], parent, row["text"], *(LABELS[row[k]] for k in ("expected", "e2b", "actual")),
                          score_text(row["e2b_evaluation"]), score_text(row["evaluation"])])
        sections.extend([f"### {group}", table(["ID", "고민 원문", "심사한 편지 또는 답장", "기대", "E2B", "31B", "E2B 점수", "31B 점수"], cases)])
    return "\n\n".join(sections) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ARCHIVE)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = render(json.loads(args.input.read_bytes()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
