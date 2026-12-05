from __future__ import annotations

import ast
import json
import math
import re
from typing import Any


LABELS = {
    "emotion": [
        "불안", "열등감/비교", "자책", "무기력", "수치심", "분노", "슬픔", "외로움",
        "혼란", "압박감", "죄책감", "좌절", "후회", "허무", "억울함", "권태",
    ],
    "situation": [
        "실패/좌절", "연애/사랑", "가족", "친구/지인", "사회/세상", "돈/경제",
        "건강/신체", "도전/변화", "상실", "시간/나이", "자아", "과업/성취", "슬럼프/번아웃",
    ],
    "solution": [
        "Motivation", "Perspective Shift", "Normative Guidance", "Isolation Relief",
        "Hope Induction", "Psychological Relief", "Reality Check", "Self-Acceptance",
        "Emotional Validation",
    ],
    "behavior": ["STOP", "START", "KEEP", "CHANGE"],
}


GUIDELINE = """[분류 가이드]
[Emotion Labels: 1-2개 선택] 불안, 열등감/비교, 자책, 무기력, 수치심, 분노, 슬픔, 외로움, 혼란, 압박감, 죄책감, 좌절, 후회, 허무, 억울함, 권태
[Situation Labels: 1-2개 선택] 실패/좌절, 연애/사랑, 가족, 친구/지인, 사회/세상, 돈/경제, 건강/신체, 도전/변화, 상실, 시간/나이, 자아, 과업/성취, 슬럼프/번아웃
[Solution Labels: 1개 선택] Motivation, Perspective Shift, Normative Guidance, Isolation Relief, Hope Induction, Psychological Relief, Reality Check, Self-Acceptance, Emotional Validation
[Behavior Labels: 1개 선택] STOP, START, KEEP, CHANGE
[출력 형식]
정제 요약: 고민의 핵심을 새로운 사실 없이 1-3문장으로 요약
분석 결과: {"emotion":["..."],"situation":["..."],"solution":"...","behavior":"..."}
위 두 줄 외의 설명이나 Markdown은 출력하지 않습니다.
"""


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value).strip()


def _unwrap_string(value: str) -> str:
    result = value.strip()
    for _ in range(3):
        try:
            parsed = ast.literal_eval(result)
        except (ValueError, SyntaxError):
            break
        if isinstance(parsed, str) and parsed != result:
            result = parsed.strip()
            continue
        break
    return result.strip().strip('"').strip("'").strip()


def parse_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return deduplicate([_unwrap_string(normalize_text(item)) for item in value if normalize_text(item)])

    text = normalize_text(value)
    if not text:
        return []
    try:
        parsed = ast.literal_eval(text)
        if isinstance(parsed, (list, tuple, set)):
            return parse_list(parsed)
        if isinstance(parsed, str):
            return [_unwrap_string(parsed)] if _unwrap_string(parsed) else []
    except (ValueError, SyntaxError):
        pass

    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    return deduplicate([_unwrap_string(part) for part in text.split(",") if _unwrap_string(part)])


def parse_single(value: Any) -> str:
    values = parse_list(value)
    return values[0] if values else ""


def deduplicate(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def normalize_record(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "worry": normalize_text(record.get("worry")),
        "case": normalize_text(record.get("case")),
        "emotion": parse_list(record.get("emotion")),
        "situation": parse_list(record.get("situation")),
        "solution": parse_single(record.get("solution")),
        "behavior": parse_single(record.get("behavior")),
    }


def validate_record(record: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not record["worry"]:
        errors.append("empty worry")
    if not record["case"]:
        errors.append("empty case")
    for key in ("emotion", "situation"):
        if not 1 <= len(record[key]) <= 2:
            errors.append(f"{key} must contain 1-2 labels")
        invalid = [value for value in record[key] if value not in LABELS[key]]
        if invalid:
            errors.append(f"invalid {key}: {invalid}")
    for key in ("solution", "behavior"):
        if record[key] not in LABELS[key]:
            errors.append(f"invalid {key}: {record[key]!r}")
    return errors


def assistant_response(record: dict[str, Any]) -> str:
    labels = {key: record[key] for key in ("situation", "emotion", "solution", "behavior")}
    return f"정제 요약: {record['case']}\n분석 결과: {json.dumps(labels, ensure_ascii=False)}"


def _json_block(text: str) -> str:
    start = text.find("{")
    if start < 0:
        return ""
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        character = text[index]
        if escaped:
            escaped = False
            continue
        if character == "\\" and in_string:
            escaped = True
            continue
        if character == '"':
            in_string = not in_string
        elif not in_string and character == "{":
            depth += 1
        elif not in_string and character == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    return ""


def parse_model_response(response: str) -> dict[str, Any]:
    result = {
        "case": "", "emotion": [], "situation": [], "solution": "", "behavior": "",
        "json_found": False, "json_parse_success": False, "raw_response": response,
    }
    before, marker, after = response.partition("분석 결과:")
    result["case"] = before.replace("정제 요약:", "").strip() if marker else ""
    label_text = after if marker else response
    block = _json_block(label_text)
    result["json_found"] = bool(block)
    if block:
        try:
            payload = json.loads(re.sub(r",\s*([}\]])", r"\1", block))
            result["json_parse_success"] = True
            result["emotion"] = parse_list(payload.get("emotion"))
            result["situation"] = parse_list(payload.get("situation"))
            result["solution"] = parse_single(payload.get("solution"))
            result["behavior"] = parse_single(payload.get("behavior"))
        except (json.JSONDecodeError, TypeError):
            pass
    return result


def valid_predictions(parsed: dict[str, Any]) -> dict[str, Any]:
    return {
        "emotion": [value for value in parsed["emotion"] if value in LABELS["emotion"]],
        "situation": [value for value in parsed["situation"] if value in LABELS["situation"]],
        "solution": parsed["solution"] if parsed["solution"] in LABELS["solution"] else "",
        "behavior": parsed["behavior"] if parsed["behavior"] in LABELS["behavior"] else "",
    }
