"""Conservatively mask named terms and Arabic numerals in Worry originals."""

from __future__ import annotations

import argparse
from collections import Counter
from html import escape
import json
from pathlib import Path
import re

AI_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORRIES = AI_ROOT / "data/labeled/worries/persona_situation_panel/persona1000_situation13_s3407/all_results.jsonl"
DEFAULT_OUTPUT = AI_ROOT / "data/retrieved/quote_worry_candidates/worry_clusters_masked_raw"
NUMBER = re.compile(r"\d+(?:[,.]\d+)*(?:\s*[-~–]\s*\d+(?:[,.]\d+)*)?")
LATIN = re.compile(r"(?<![A-Za-z])[A-Za-z][A-Za-z0-9.+-]{1,}(?![A-Za-z])")
GENERIC_TERMS = {
    "완수", "기계실",
}


def mask_text(value: str, kiwi: object) -> tuple[str, list[str], list[str]]:
    spans: list[tuple[int, int, str, str]] = []
    for token in kiwi.tokenize(value):
        if token.tag == "NNP" and len(token.form) >= 2 and token.form not in GENERIC_TERMS:
            spans.append((token.start, token.start + token.len, "[명칭]", "name"))
    for match in LATIN.finditer(value):
        if match.group() not in GENERIC_TERMS:
            spans.append((match.start(), match.end(), "[명칭]", "name"))
    for match in NUMBER.finditer(value):
        if not value[match.end():].startswith(("인", "세대")):
            spans.append((match.start(), match.end(), "[숫자]", "number"))
    spans.sort(key=lambda item: (item[0], -(item[1] - item[0])))

    pieces, names, numbers = [], [], []
    end = 0
    for start, stop, replacement, kind in spans:
        if start < end:
            continue
        pieces.extend((value[end:start], replacement))
        (names if kind == "name" else numbers).append(value[start:stop])
        end = stop
    pieces.append(value[end:])
    return "".join(pieces), names, numbers


def render_audit(rows: list[dict], path: Path) -> None:
    articles = []
    for row in rows:
        articles.append(
            "<article><h2>" + escape(row["sample_id"]) + "</h2>"
            + "<p>" + escape(row["worry"]) + "</p>"
            + "<p class='masked'>" + escape(row["masked_worry"]) + "</p>"
            + "<small>" + escape(", ".join(row["masked_names"] + row["masked_numbers"])) + "</small></article>"
        )
    page = """<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>걱정 원문 가림 점검</title><style>*{box-sizing:border-box}body{margin:0;background:#f4f7f6;color:#263334;font:14px/1.6 system-ui,sans-serif;letter-spacing:0}
main{max-width:1050px;margin:auto;padding:24px}h1{font-size:22px}h2{font-size:13px;color:#52666a;margin:0 0 6px}article{background:#fff;border-top:1px solid #d7e0de;padding:15px 0}
p{margin:5px 0;white-space:pre-wrap}.masked{color:#176b59;font-weight:600}small{color:#687b7e}@media(max-width:600px){main{padding:14px}}</style>
<main><h1>걱정 원문 가림 점검</h1>""" + "".join(articles) + "</main></html>"
    path.write_text(page, encoding="utf-8")


def mask_dataset(worries_path: Path = DEFAULT_WORRIES, output_dir: Path = DEFAULT_OUTPUT) -> dict:
    from kiwipiepy import Kiwi

    with worries_path.open(encoding="utf-8") as source:
        worries = [json.loads(line) for line in source if line.strip()]
    kiwi = Kiwi()
    output_dir.mkdir(parents=True, exist_ok=True)
    counts: Counter = Counter()
    names: Counter = Counter()
    rows = []
    for row in worries:
        masked, found_names, found_numbers = mask_text(row["worry"], kiwi)
        rows.append({
            "sample_id": str(row["sample_id"]),
            "worry": row["worry"],
            "masked_worry": masked,
            "masked_names": found_names,
            "masked_numbers": found_numbers,
        })
        counts["changed"] += masked != row["worry"]
        counts["name_mentions"] += len(found_names)
        counts["number_mentions"] += len(found_numbers)
        names.update(found_names)
    with (output_dir / "masked_worries.jsonl").open("w", encoding="utf-8", newline="\n") as target:
        for row in rows:
            target.write(json.dumps(row, ensure_ascii=False) + "\n")
    changed = [row for row in rows if row["masked_worry"] != row["worry"]]
    sample = changed[::max(1, len(changed) // 100)][:101]
    render_audit(sample, output_dir / "mask_audit.html")
    report = {
        "total": len(rows),
        **counts,
        "changed_rate": counts["changed"] / len(rows),
        "top_masked_names": names.most_common(30),
        "method": "Kiwi NNP (2+ characters), Latin tokens, Arabic numerals",
    }
    (output_dir / "mask_statistics.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worries", type=Path, default=DEFAULT_WORRIES)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(json.dumps(mask_dataset(args.worries, args.output_dir), ensure_ascii=False, indent=2))
