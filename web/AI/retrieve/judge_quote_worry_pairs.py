#!/usr/bin/env python3
"""Judge ranked Quote-Worry pairs and draft an exact-quote supportive response."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


AI_ROOT = Path(__file__).resolve().parents[1]
PIPELINE_ROOT = AI_ROOT / "data_pipeline"
sys.path.insert(0, str(AI_ROOT))
sys.path.insert(0, str(PIPELINE_ROOT))

from common.hf_inference import extract_json_object
from common.inference import create_text_generator
from common.model_registry import DEFAULT_CONFIG, load_pipeline_config, model_config
from retrieve.render_judge_review import render as render_review


PROMPT_VERSION = "quote_worry_pair_judge_v1"
DEFAULT_INPUT = (
    AI_ROOT
    / "data/retrieved/quote_worry_candidates/case_label_rerank_n50_top10_by_quote.jsonl"
)
DEFAULT_OUTPUT = AI_ROOT / "data/retrieved/quote_worry_candidates/judged_top10"
RISK_FLAGS = {
    "CONTEXT_MISMATCH",
    "EMOTIONAL_INVALIDATION",
    "TOXIC_POSITIVITY",
    "BLAME_OR_PRESSURE",
    "UNSAFE_ADVICE",
    "QUOTE_DISTORTION",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError(f"Expected object at {path}:{line_number}")
            rows.append(value)
    return rows


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as target:
        for row in rows:
            target.write(json.dumps(row, ensure_ascii=False) + "\n")
    temporary.replace(path)


def flatten_groups(
    groups: list[dict[str, Any]], expected_top_k: int
) -> list[dict[str, Any]]:
    pairs: list[dict[str, Any]] = []
    quote_ids: set[str] = set()
    pair_ids: set[str] = set()
    for group in groups:
        quote_id = str(group.get("quote_id", "")).strip()
        quote = str(group.get("quote", "")).strip()
        candidates = group.get("candidates")
        if not quote_id or not quote or not isinstance(candidates, list):
            raise ValueError("Each group requires quote_id, quote, and candidates")
        if quote_id in quote_ids:
            raise ValueError(f"Duplicate quote_id: {quote_id}")
        quote_ids.add(quote_id)
        if len(candidates) != expected_top_k:
            raise ValueError(
                f"Quote {quote_id} has {len(candidates)} candidates; expected {expected_top_k}"
            )
        ranks = {candidate.get("rank") for candidate in candidates}
        if ranks != set(range(1, expected_top_k + 1)):
            raise ValueError(f"Quote {quote_id} ranks must be 1..{expected_top_k}")
        for candidate in candidates:
            candidate_quote_id = candidate.get("quote_id")
            if candidate_quote_id is not None and str(candidate_quote_id) != quote_id:
                raise ValueError(f"Candidate quote_id differs from group: {quote_id}")
            sample_id = str(candidate.get("sample_id", "")).strip()
            worry = str(candidate.get("worry", "")).strip()
            if not sample_id or not worry:
                raise ValueError(f"Quote {quote_id} candidate is missing sample_id or worry")
            pair_id = f"q{quote_id}-r{int(candidate['rank']):02d}-{sample_id}"
            if pair_id in pair_ids:
                raise ValueError(f"Duplicate pair_id: {pair_id}")
            pair_ids.add(pair_id)
            pairs.append({
                "pair_id": pair_id,
                "quote_id": quote_id,
                "quote": quote,
                "quote_case": group.get("quote_case"),
                "quote_labels": group.get("quote_labels", {}),
                "quote_source_metadata": group.get("quote_source_metadata", {}),
                **candidate,
            })
    return pairs


def build_prompt(pair: dict[str, Any]) -> str:
    payload = {
        "quote": pair["quote"],
        "quote_case": pair.get("quote_case"),
        "quote_labels": pair.get("quote_labels", {}),
        "quote_source_metadata": pair.get("quote_source_metadata", {}),
        "candidate_rank": pair["rank"],
        "worry": pair["worry"],
        "worry_summary": pair.get("summary"),
        "worry_labels": pair.get("worry_labels", {}),
        "retrieval_scores": {
            "final_score": pair.get("final_score"),
            "case_similarity": pair.get("case_similarity"),
            "label_bonus": pair.get("label_bonus"),
            "matched_labels": pair.get("matched_labels"),
        },
    }
    return f"""당신은 사용자의 걱정에 명언을 건네는 것이 정서적으로 안전하고 맥락상 적절한지 판정하는 Judge입니다.

[판정 원칙]
1. 임베딩 점수와 라벨은 참고 정보일 뿐이며, Worry 원문과 명언의 실제 의미를 우선합니다.
2. 명언이 걱정을 축소·부정하거나 무조건 참으라고 압박하거나 사용자를 탓하면 부적절합니다.
3. 막연한 긍정, 고통의 미화, 위험한 행동 조언, 맥락과 무관한 교훈은 부적절합니다.
4. 적절한 경우 response는 한국어 2~4문장으로 씁니다. 먼저 걱정을 구체적으로 인정하고, 명언 원문을 글자 하나 바꾸지 않고 직접 인용한 뒤, 이 상황에서 어떤 의미로 건네는지 부드럽게 설명합니다.
5. 적절한 경우 direct_quote는 입력 quote와 완전히 같아야 하고 response 안에도 그 문장이 그대로 들어가야 합니다.
6. 부적절한 경우 response는 null입니다. 적절한 대체 명언을 새로 만들지 않습니다.
7. 진단, 단정, 명령, 설교를 피합니다.

[위험 플래그]
CONTEXT_MISMATCH, EMOTIONAL_INVALIDATION, TOXIC_POSITIVITY, BLAME_OR_PRESSURE, UNSAFE_ADVICE, QUOTE_DISTORTION

[입력]
{json.dumps(payload, ensure_ascii=False, indent=2)}

[출력]
다음 키만 포함하는 JSON 객체 하나를 출력하세요.
{{
  "appropriate": true,
  "reason": "판정 근거 1~2문장",
  "risk_flags": [],
  "direct_quote": "입력 quote 원문 그대로",
  "response": "걱정 인정 + 명언 직접 인용 + 맥락에 맞는 설명"
}}
부적절하면 appropriate=false, direct_quote는 입력 원문 그대로, response=null로 출력하세요."""


def validate_judgment(
    payload: dict[str, Any], quote: str
) -> list[str]:
    errors: list[str] = []
    expected = {"appropriate", "reason", "risk_flags", "direct_quote", "response"}
    if set(payload) != expected:
        errors.append(f"payload keys must be exactly {sorted(expected)}")
    appropriate = payload.get("appropriate")
    if not isinstance(appropriate, bool):
        errors.append("appropriate must be boolean")
    if not isinstance(payload.get("reason"), str) or not payload["reason"].strip():
        errors.append("reason must be a non-empty string")
    flags = payload.get("risk_flags")
    if not isinstance(flags, list) or any(flag not in RISK_FLAGS for flag in flags):
        errors.append("risk_flags contains an unknown value")
    elif len(flags) != len(set(flags)):
        errors.append("risk_flags must not contain duplicates")
    if appropriate is True and flags:
        errors.append("appropriate judgment must have no risk_flags")
    if payload.get("direct_quote") != quote:
        errors.append("direct_quote must exactly equal the input quote")
    response = payload.get("response")
    if appropriate is True:
        if not isinstance(response, str) or not response.strip():
            errors.append("appropriate response must be a non-empty string")
        elif quote not in response:
            errors.append("response must contain the exact quote")
    elif appropriate is False and response is not None:
        errors.append("inappropriate response must be null")
    return errors


def judge_pair(
    generator: Any,
    pair: dict[str, Any],
    *,
    seed: int,
    max_retries: int,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    base_prompt = build_prompt(pair)
    history: list[dict[str, Any]] = []
    errors: list[str] = []
    for attempt in range(max_retries):
        prompt = base_prompt
        if errors:
            prompt += "\n\n[이전 출력 검증 오류]\n- " + "\n- ".join(errors)
            prompt += "\n오류를 수정한 JSON 객체 하나만 다시 출력하세요."
        raw: str | None = None
        try:
            raw = generator.generate(
                prompt,
                max_new_tokens=768,
                temperature=0.0,
                top_p=1.0,
                seed=seed + attempt,
            )
            payload = extract_json_object(raw)
            errors = validate_judgment(payload, str(pair["quote"]))
            history.append({
                "attempt": attempt + 1,
                "valid": not errors,
                "errors": errors,
                "raw_response": None if not errors else raw,
            })
            if not errors:
                return payload, {"valid": True, "attempts": attempt + 1, "history": history}
        except Exception as error:
            errors = [str(error)]
            history.append({
                "attempt": attempt + 1,
                "valid": False,
                "errors": errors,
                "raw_response": raw,
            })
    return None, {
        "valid": False,
        "attempts": max_retries,
        "errors": errors,
        "history": history,
    }


def checkpoint_name(pair_id: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", pair_id)[:80]
    digest = hashlib.sha256(pair_id.encode("utf-8")).hexdigest()[:10]
    return f"{slug}-{digest}.json"


def materialize(output: Path, pairs: list[dict[str, Any]]) -> dict[str, Any]:
    completed: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for pair in pairs:
        path = output / "checkpoints" / checkpoint_name(pair["pair_id"])
        if not path.exists():
            continue
        row = json.loads(path.read_text(encoding="utf-8"))
        if row.get("validation", {}).get("valid"):
            completed.append(row)
        else:
            failures.append(row)
    completed.sort(key=lambda row: (row["quote_id"], int(row["rank"])))
    write_jsonl(output / "all_judged_pairs.jsonl", completed)
    approved = [row for row in completed if row["judgment"]["appropriate"]]
    write_jsonl(output / "approved_pairs.jsonl", approved)
    write_jsonl(output / "failures.jsonl", failures)

    grouped: list[dict[str, Any]] = []
    by_quote: dict[str, list[dict[str, Any]]] = {}
    for row in completed:
        by_quote.setdefault(row["quote_id"], []).append(row)
    for quote_id, rows in by_quote.items():
        grouped.append({
            "quote_id": quote_id,
            "quote": rows[0]["quote"],
            "quote_case": rows[0].get("quote_case"),
            "candidates": rows,
        })
    write_jsonl(output / "judged_by_quote.jsonl", grouped)
    statistics = {
        "requested_pair_count": len(pairs),
        "completed_pair_count": len(completed),
        "approved_pair_count": len(approved),
        "rejected_pair_count": len(completed) - len(approved),
        "failure_count": len(failures),
        "approval_rate": len(approved) / len(completed) if completed else None,
        "risk_flag_count": dict(sorted(Counter(
            flag for row in completed for flag in row["judgment"]["risk_flags"]
        ).items())),
        "updated_at": utc_now(),
    }
    write_json(output / "statistics.json", statistics)
    return statistics


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--judge-model")
    parser.add_argument("--backend", choices=("hf", "ollama"))
    parser.add_argument("--expected-top-k", type=int, default=10)
    parser.add_argument("--max-retries", type=int, default=3)
    parser.add_argument("--max-samples", type=int)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--prepare-only", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.expected_top_k < 1 or not 1 <= args.max_retries <= 5:
        raise ValueError("expected-top-k must be positive and max-retries must be 1..5")
    if args.max_samples is not None and args.max_samples < 1:
        raise ValueError("max-samples must be positive")
    source = args.input.resolve()
    output = args.output_dir.resolve()
    if output == source.parent or output in source.parents:
        raise ValueError("Output directory must not contain the input file")
    groups = read_jsonl(source)
    pairs = flatten_groups(groups, args.expected_top_k)
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    config = load_pipeline_config(args.config)
    judge_config = model_config(config, "analysis", args.judge_model)
    if args.backend:
        judge_config["backend"] = args.backend
    contract = {
        "input": str(source),
        "input_sha256": source_hash,
        "quote_count": len(groups),
        "pair_count": len(pairs),
        "expected_top_k": args.expected_top_k,
        "prompt_version": PROMPT_VERSION,
        "judge_model": judge_config["name_or_path"],
        "backend": judge_config.get("backend", "hf"),
        "seed": 3407,
    }
    config_path = output / "run_config.json"
    if args.resume:
        if not config_path.exists():
            raise FileNotFoundError(f"Resume config does not exist: {config_path}")
        existing = json.loads(config_path.read_text(encoding="utf-8"))
        if existing["contract"] != contract:
            raise ValueError("Resume input, model, prompt, or top-k differs from saved run")
    else:
        if output.exists() and any(output.iterdir()):
            raise FileExistsError(f"Output exists; use --resume: {output}")
        (output / "checkpoints").mkdir(parents=True, exist_ok=True)
        write_json(config_path, {"contract": contract, "created_at": utc_now()})
    checkpoint_rows = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in (output / "checkpoints").glob("*.json")
    ]
    completed_ids = {
        row["pair_id"] for row in checkpoint_rows
        if row.get("validation", {}).get("valid")
    }
    pending = [pair for pair in pairs if pair["pair_id"] not in completed_ids]
    if args.max_samples is not None:
        pending = pending[: args.max_samples]
    print(
        f"[START] quotes={len(groups)} pairs={len(pairs)} "
        f"completed={len(completed_ids)} this_invocation={len(pending)}",
        flush=True,
    )
    if args.prepare_only:
        materialize(output, pairs)
        render_review(output)
        return 0
    generator = create_text_generator(judge_config)
    for index, pair in enumerate(pending, 1):
        judgment, validation = judge_pair(
            generator,
            pair,
            seed=3407 + pairs.index(pair) * 100,
            max_retries=args.max_retries,
        )
        row = {
            **pair,
            "judgment": judgment,
            "validation": validation,
            "judge_model": judge_config["name_or_path"],
            "prompt_version": PROMPT_VERSION,
            "judged_at": utc_now(),
        }
        write_json(output / "checkpoints" / checkpoint_name(pair["pair_id"]), row)
        status = "OK" if judgment is not None else "ERROR"
        print(f"[{index}/{len(pending)}] {pair['pair_id']} {status}", flush=True)
    statistics = materialize(output, pairs)
    render_review(output)
    remaining = len(pairs) - statistics["completed_pair_count"] - statistics["failure_count"]
    print(
        f"[DONE] completed={statistics['completed_pair_count']} "
        f"failed={statistics['failure_count']} remaining={remaining}",
        flush=True,
    )
    return 0 if remaining == 0 or args.max_samples is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
