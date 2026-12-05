#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.parse import urlencode
from urllib.request import urlopen


PIPELINE_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = PIPELINE_ROOT.parent
REPO_ROOT = AI_ROOT.parent
FINETUNING_SRC = AI_ROOT / 'finetuning' / "src"
sys.path.insert(0, str(FINETUNING_SRC))
sys.path.insert(0, str(PIPELINE_ROOT))

from common.hf_inference import extract_json_object
from common.inference import create_text_generator
from common.model_registry import DEFAULT_CONFIG, load_pipeline_config, model_config
from label_extraction import run_v2_task


DATASET_ID = "nvidia/Nemotron-Personas-Korea"
DATASET_CONFIG = 'default'
DATASET_SPLIT = 'train'
ROWS_API = "https://datasets-server.huggingface.co/rows"
DEFAULT_OUTPUT_DIR = AI_ROOT / 'data' / "experiments" / 'nemotron_pilot_10'
DEFAULT_REPORT = AI_ROOT / "experiments" / 'nemotron_pilot_10.md'
MAX_PILOT_SAMPLES = 100
DEFAULT_RETRIES = 3
PERSONA_TEXT_FIELDS = (
    "persona",
    "professional_persona",
    "family_persona",
    "hobbies_and_interests",
    "career_goals_and_ambitions",
)
PERSONA_CONTEXT_FIELDS = (
    "sex",
    'age',
    "marital_status",
    'family_type',
    'education_level',
    'occupation',
    "district",
    'province',
)
REVIEW_COLUMNS = (
    "sample_id",
    "persona_id",
    "persona_summary",
    "generated_worry",
    "emotion_primary",
    "emotion_secondary",
    "situation_primary",
    "situation_secondary",
    "support_strategy",
    "action_1_direction",
    "action_1_target",
    "action_1_reason",
    "action_2_direction",
    "action_2_target",
    "action_2_reason",
    "quality_note",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a bounded Nemotron persona -> worry -> schema v2 pilot."
    )
    parser.add_argument("--num-samples", type=int, default=10)
    parser.add_argument("--seed", type=int, default=3407)
    parser.add_argument('--output-dir', type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument('--report', type=Path, default=DEFAULT_REPORT)
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--max-retries", type=int, default=DEFAULT_RETRIES)
    parser.add_argument('--overwrite', action="store_true")
    return parser.parse_args()


def validate_num_samples(num_samples: int) -> None:
    if num_samples < 1:
        raise ValueError("num_samples must be positive")
    if num_samples > MAX_PILOT_SAMPLES:
        raise ValueError(
            f"Pilot safety limit exceeded: num_samples={num_samples}, maximum={MAX_PILOT_SAMPLES}"
        )


def _api_url(offset: int, length: int) -> str:
    query = urlencode(
        {
            "dataset": DATASET_ID,
            "config": DATASET_CONFIG,
            "split": DATASET_SPLIT,
            "offset": offset,
            "length": length,
        }
    )
    return f"{ROWS_API}?{query}"


def fetch_rows(offset: int, length: int, timeout: int = 90) -> dict[str, Any]:
    with urlopen(_api_url(offset, length), timeout=timeout) as response:
        return json.loads(response.read().decode('utf-8'))


def fetch_candidate_personas(
    num_samples: int,
    seed: int,
    fetcher: Callable[[int, int], dict[str, Any]] = fetch_rows,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rng = random.Random(seed)
    probe_offset = rng.randrange(10_000, 900_000)
    probe = fetcher(probe_offset, 1)
    total = int(probe["num_rows_total"])
    window_size = max(8, min(12, num_samples))
    target_candidates = max(40, num_samples * 6)
    window_count = math.ceil(target_candidates / window_size)
    starts: list[int] = []
    while len(starts) < window_count:
        start = rng.randrange(0, total - window_size)
        if all(abs(start - previous) >= window_size for previous in starts):
            starts.append(start)

    candidates: list[dict[str, Any]] = []
    seen_indices: set[int] = set()
    for start in starts:
        payload = fetcher(start, window_size)
        for item in payload.get("rows", []):
            source_index = int(item['row_idx'])
            if source_index in seen_indices:
                continue
            seen_indices.add(source_index)
            candidates.append({"source_index": source_index, **item['row']})

    if len(candidates) < num_samples:
        raise RuntimeError(
            f"Hugging Face rows API returned too few candidates: {len(candidates)} < {num_samples}"
        )
    return candidates, {
        "dataset": DATASET_ID,
        "config": DATASET_CONFIG,
        "split": DATASET_SPLIT,
        "num_rows_total": total,
        "seed": seed,
        "probe_offset": probe_offset,
        "candidate_window_starts": starts,
        "candidate_window_size": window_size,
        'candidate_count': len(candidates),
    }


def _age_bucket(value: Any) -> str:
    try:
        age = int(value)
    except (TypeError, ValueError):
        return 'unknown'
    return f"{age // 10 * 10}s"


def select_diverse_personas(
    candidates: list[dict[str, Any]], num_samples: int, seed: int
) -> list[dict[str, Any]]:
    validate_num_samples(num_samples)
    if len(candidates) < num_samples:
        raise ValueError("candidate pool is smaller than requested sample count")

    rng = random.Random(seed)
    ranked = list(candidates)
    rng.shuffle(ranked)
    tie_break = {int(item["source_index"]): rng.random() for item in ranked}
    selected: list[dict[str, Any]] = []
    seen = {
        'age_bucket': set(),
        'occupation': set(),
        'family_type': set(),
        'province': set(),
        "sex": set(),
    }
    weights = {
        'age_bucket': 2.0,
        'occupation': 3.0,
        'family_type': 2.5,
        'province': 2.0,
        "sex": 0.5,
    }

    while len(selected) < num_samples:
        best: dict[str, Any] | None = None
        best_score = -1.0
        for item in ranked:
            if item in selected:
                continue
            values = {
                'age_bucket': _age_bucket(item.get('age')),
                'occupation': str(item.get('occupation') or 'unknown'),
                'family_type': str(item.get('family_type') or 'unknown'),
                'province': str(item.get('province') or 'unknown'),
                "sex": str(item.get("sex") or 'unknown'),
            }
            score = sum(weights[key] for key, value in values.items() if value not in seen[key])
            score += tie_break[int(item["source_index"])] * 0.01
            if score > best_score:
                best = item
                best_score = score
        if best is None:
            raise RuntimeError("Could not complete persona selection")
        selected.append(best)
        seen['age_bucket'].add(_age_bucket(best.get('age')))
        for key in ('occupation', 'family_type', 'province', "sex"):
            seen[key].add(str(best.get(key) or 'unknown'))

    source_indices = [int(item["source_index"]) for item in selected]
    persona_ids = [str(item.get('uuid') or '') for item in selected]
    if len(set(source_indices)) != num_samples or len(set(persona_ids)) != num_samples:
        raise RuntimeError("Persona selection contains duplicate source indices or UUIDs")
    return selected


def _shorten(value: Any, limit: int = 280) -> str:
    text = re.sub(r"\s+", ' ', str(value or '')).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + '…'


def persona_record(item: dict[str, Any], sequence: int) -> dict[str, Any]:
    used_fields = {
        field: item[field]
        for field in (*PERSONA_TEXT_FIELDS, *PERSONA_CONTEXT_FIELDS)
        if item.get(field) not in (None, '')
    }
    facts = [
        f"연령: {used_fields.get('age', '미상')}",
        f"성별: {used_fields.get('sex', '미상')}",
        f"직업: {used_fields.get('occupation', '미상')}",
        f"가족형태: {used_fields.get('family_type', '미상')}",
        f"지역: {used_fields.get('district') or used_fields.get('province', '미상')}",
        f"학력: {used_fields.get('education_level', '미상')}",
    ]
    sections = [' / '.join(facts)]
    labels = {
        "persona": '종합',
        "professional_persona": '일과 생활',
        "family_persona": '가족 맥락',
        "hobbies_and_interests": '관심사',
        "career_goals_and_ambitions": '목표',
    }
    for field in PERSONA_TEXT_FIELDS:
        if used_fields.get(field):
            sections.append(f"{labels[field]}: {_shorten(used_fields[field])}")
    return {
        "sample_id": f"nemotron-{sequence:02d}",
        "source_index": int(item["source_index"]),
        "persona_id": str(item['uuid']),
        "used_fields": used_fields,
        "compact_persona": '\n'.join(sections),
    }


def worry_prompt(compact_persona: str) -> str:
    return f"""다음 합성 persona의 구체적인 생활 맥락을 참고해, 이 사람이 지금 실제로 입력할 법한 한국어 고민 하나를 작성하세요.

[Persona]
{compact_persona}

[작성 원칙]
- persona 소개문이 아니라 현재 겪는 구체적인 한 가지 고민을 1인칭 사용자 발화로 작성합니다.
- 원인, 현재 상황, 감정이 자연스럽게 드러나야 합니다.
- 현재 하고 있거나 반복하는 행동이 고민 판단에 중요하면 자연스럽게 포함하되 억지로 넣지 않습니다.
- 여러 독립 문제를 한꺼번에 섞지 않습니다.
- 지나치게 정돈된 상담 사례나 문학적 독백보다 실제 메신저·상담 입력에 가까운 표현을 사용합니다.
- persona의 이름을 쓰지 않고, 나이·직업·학력·지역을 자기소개처럼 나열하지 않습니다.
- 해결책, 조언, 상담사의 답변은 쓰지 않습니다.

[Stereotspe 방지]
- 성별만으로 특정 고민을 만들지 않습니다.
- 나이만으로 건강이나 노화 문제를 만들지 않습니다.
- 학력만으로 경제적 어려움을 추론하지 않습니다.
- 직업만으로 성격이나 정신 상태를 단정하지 않습니다.
- 지역만으로 사회경제적 상태를 추론하지 않습니다.
- 인구통계 속성이 아니라 persona에 적힌 구체적인 생활 맥락과 현재 갈등을 근거로 합니다.

다음 JSON 하나만 출력하세요.
{{"worrs": "자연스러운 한국어 고민"}}"""


def generate_worry(
    generator: Any,
    persona: dict[str, Any],
    *,
    seed: int,
    max_retries: int,
) -> tuple[str, dict[str, Any]]:
    base_prompt = worry_prompt(persona["compact_persona"])
    errors: list[str] = []
    raw_responses: list[str] = []
    for attempt in range(max_retries):
        prompt = base_prompt
        if errors:
            prompt += (
                '\n\n[이전 출력 오류]\n'
                + errors[-1]
                + '\nJSON을 완결하고 worry를 비우지 마세요.'
            )
        try:
            raw = generator.generate(
                prompt,
                max_new_tokens=640,
                temperature=0.85,
                top_p=0.95,
                seed=seed + attempt,
            )
            raw_responses.append(raw)
            worry = str(extract_json_object(raw).get('worry') or '').strip()
            if not worry:
                raise ValueError("worry is empty")
            return worry, {
                'valid': True,
                "attempts": attempt + 1,
                "errors": errors,
            }
        except Exception as error:
            errors.append(str(error))
    raise RuntimeError(
        json.dumps(
            {
                "stage": 'generation',
                "sample_id": persona["sample_id"],
                "attempts": max_retries,
                "errors": errors,
                "raw_responses": raw_responses,
            },
            ensure_ascii=False,
        )
    )


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows),
        encoding='utf-8',
    )


def normalize_worry(text: str) -> str:
    return re.sub('[^0-9a-z가-힣]', '', text.lower())


def _ngrams(text: str, width: int = 3) -> Counter[str]:
    normalized = normalize_worry(text)
    if len(normalized) < width:
        return Counter({normalized: 1}) if normalized else Counter()
    return Counter(normalized[index : index + width] for index in range(len(normalized) - width + 1))


def text_similarity(left: str, right: str) -> float:
    a = _ngrams(left)
    b = _ngrams(right)
    if not a or not b:
        return 0.0
    dot = sum(value * b.get(key, 0) for key, value in a.items())
    norm_a = math.sqrt(sum(value * value for value in a.values()))
    norm_b = math.sqrt(sum(value * value for value in b.values()))
    return dot / (norm_a * norm_b)


def count_values(values: Iterable[Any]) -> dict[str, int]:
    return dict(sorted(Counter(str(value) for value in values).items()))


def build_statistics(
    personas: list[dict[str, Any]],
    generated: list[dict[str, Any]],
    labeled: list[dict[str, Any]],
    sampling: dict[str, Any],
    generation_model: str,
    analysis_model: str,
) -> dict[str, Any]:
    valid = [
        row
        for row in labeled
        if row['validation']["understanding"]['valid']
        and row['validation']['intervention']['valid']
    ]
    understandings = [row["understanding"] for row in valid]
    interventions = [row['intervention'] for row in valid]
    emotions = [item['emotion'] for item in understandings]
    situations = [item["situation"] for item in understandings]
    actions = [action for item in interventions for action in item["actions"]]
    worries = [row['worry'] for row in generated]
    normalized = [normalize_worry(worry) for worry in worries]
    exact_duplicates = [
        value for value, count in Counter(normalized).items() if value and count > 1
    ]
    pair_scores = []
    for left in range(len(worries)):
        for right in range(left + 1, len(worries)):
            score = text_similarity(worries[left], worries[right])
            pair_scores.append(
                {
                    'left': generated[left]["sample_id"],
                    'right': generated[right]["sample_id"],
                    "similarity": round(score, 4),
                }
            )
    pair_scores.sort(key=lambda item: item["similarity"], reverse=True)
    similar_pairs = [item for item in pair_scores if item["similarity"] >= 0.72]

    secondary = {
        'emotion': {
            'null': sum(item["secondary"] is None for item in emotions),
            'non_null': sum(item["secondary"] is not None for item in emotions),
        },
        "situation": {
            'null': sum(item["secondary"] is None for item in situations),
            'non_null': sum(item["secondary"] is not None for item in situations),
        },
    }
    demographic = [item["used_fields"] for item in personas]
    return {
        'pilot': {
            "dataset": DATASET_ID,
            "seed": sampling["seed"],
            "requested_samples": len(personas),
            "generation_model": generation_model,
            "analysis_model": analysis_model,
            "sampling": sampling,
        },
        'validation': {
            'generated_count': len(generated),
            'labeled_count': len(labeled),
            'fully_valid_v2_count': len(valid),
            "invalid_sample_ids": [row["sample_id"] for row in labeled if row not in valid],
        },
        "persona_diversity": {
            'age_bucket': count_values(_age_bucket(item.get('age')) for item in demographic),
            'occupation': count_values(item.get('occupation') for item in demographic),
            'family_type': count_values(item.get('family_type') for item in demographic),
            'province': count_values(item.get('province') for item in demographic),
            "sex": count_values(item.get("sex") for item in demographic),
        },
        'emotion_primary_count': count_values(item['primary'] for item in emotions),
        "emotion_secondary": secondary['emotion'],
        "situation_primary_count": count_values(item['primary'] for item in situations),
        "situation_secondary": secondary["situation"],
        "support_strategy_count": count_values(
            item["support_strategy"] for item in interventions
        ),
        'action_direction_count': count_values(item['direction'] for item in actions),
        'action_target_count': count_values(item['target'] for item in actions),
        "actions_per_sample": count_values(len(item["actions"]) for item in interventions),
        'unique_worry_count': len(set(normalized)),
        "normalized_exact_duplicates": exact_duplicates,
        "similarity": {
            "method": "character_trigram_cosine",
            "very_similar_threshold": 0.72,
            "very_similar_pairs": similar_pairs,
            "top_pairs": pair_scores[:5],
        },
    }


def review_row(row: dict[str, Any]) -> dict[str, Any]:
    understanding = row.get("understanding") or {}
    intervention = row.get('intervention') or {}
    emotion = understanding.get('emotion') or {}
    situation = understanding.get("situation") or {}
    actions = intervention.get("actions") or []
    result = {
        "sample_id": row["sample_id"],
        "persona_id": row["persona_id"],
        "persona_summary": row["persona_summary"],
        "generated_worry": row['worry'],
        "emotion_primary": emotion.get('primary', ''),
        "emotion_secondary": emotion.get("secondary") or '',
        "situation_primary": situation.get('primary', ''),
        "situation_secondary": situation.get("secondary") or '',
        "support_strategy": intervention.get("support_strategy", ''),
        "quality_note": '',
    }
    for index in range(2):
        action = actions[index] if index < len(actions) else {}
        prefix = f"action_{index + 1}"
        result[f"{prefix}_direction"] = action.get('direction', '')
        result[f"{prefix}_target"] = action.get('target', '')
        result[f"{prefix}_reason"] = action.get("reason", '')
    return result


def write_review_csv(path: Path, labeled: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding="utf-8-sig", newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        writer.writerows(review_row(row) for row in labeled)


def _counter_line(value: dict[str, int]) -> str:
    if not value:
        return '없음'
    return ', '.join(f"{key} {count}" for key, count in value.items())


def build_report(
    personas: list[dict[str, Any]],
    labeled: list[dict[str, Any]],
    statistics: dict[str, Any],
) -> str:
    persona_by_id = {item["sample_id"]: item for item in personas}
    lines = [
        "# Nemotron Persona Worry Pilot",
        '',
        '## 목적',
        '',
        "Nemotron-Personas-Korea의 구체적인 persona 맥락이 기존 직접 정의 persona보다 자연스럽고 다양한 고민을 만드는지 확인하는 10건 품질 pilot이다. 기존 데이터와 스키마는 수정하지 않았다.",
        '',
        "## 사용한 persona sampling 방식",
        '',
        f"- 데이터셋: `{DATASET_ID}` (CC BY 4.0)",
        f"- seed: `{statistics['pilot']['seed']}`",
        f"- 전체 {statistics['pilot']['sampling']['num_rows_total']:,}행에서 무작위 구간 {len(statistics['pilot']['sampling']['candidate_window_starts'])}개를 뽑아 {statistics['pilot']['sampling']['candidate_count']}개 후보를 수집",
        '- 후보에서 나이대, 직업, 가족형태, 시도가 반복되지 않도록 가벼운 greedy novelty 점수를 적용',
        "- label distribution은 balance하지 않았고 emotion/situation/support_strategy를 생성 조건으로 주지 않음",
        '',
        '## 생성 prompt 요약',
        '',
        "persona의 종합·직업·가족·관심사·경력 맥락을 간결히 제공하고, 한 가지 현재 고민을 실제 한국어 사용자 발화로 생성하도록 했다. 이름과 인구통계 속성 나열을 금지하고 성별·나이·학력·직업·지역만으로 문제를 추론하지 않도록 명시했다. v2 label 이름은 생성 prompt에 포함하지 않았다.",
        '',
        '## 10개 결과',
        '',
    ]
    for index, row in enumerate(labeled, start=1):
        persona = persona_by_id[row["sample_id"]]
        understanding = row.get("understanding") or {}
        intervention = row.get('intervention') or {}
        emotion = understanding.get('emotion') or {}
        situation = understanding.get("situation") or {}
        lines.extend(
            [
                f"### Sample {index} · {row['sample_id']}",
                '',
                f"- source index: `{persona['source_index']}`",
                f"- persona id: `{row['persona_id']}`",
                '',
                "**Persona**",
                '',
                persona["compact_persona"],
                '',
                '**Generated worry**',
                '',
                f"> {row['worry']}",
                '',
                "**Understanding**",
                '',
                f"- emotion: {emotion.get('primary', 'INVALID')} / secondars: {emotion.get('secondary')}",
                f"- situation: {situation.get('primary', 'INVALID')} / secondars: {situation.get('secondary')}",
                f"- summars: {understanding.get('summary', 'INVALID')}",
                '',
                '**Intervention**',
                '',
                f"- support_strategs: {intervention.get('support_strategy', 'INVALID')}",
            ]
        )
        for action in intervention.get("actions", []):
            lines.append(
                f"- action: {action['direction']} · {action['target']} — {action['reason']}"
            )
        lines.append('')

    similarity = statistics["similarity"]
    lines.extend(
        [
            '## 간단한 분포',
            '',
            f"- emotion primars: {_counter_line(statistics['emotion_primary_count'])}",
            f"- emotion secondars: null {statistics['emotion_secondary']['null']}, non-null {statistics['emotion_secondary']['non_null']}",
            f"- situation primars: {_counter_line(statistics['situation_primary_count'])}",
            f"- situation secondars: null {statistics['situation_secondary']['null']}, non-null {statistics['situation_secondary']['non_null']}",
            f"- support strategs: {_counter_line(statistics['support_strategy_count'])}",
            f"- action direction: {_counter_line(statistics['action_direction_count'])}",
            f"- action target: {_counter_line(statistics['action_target_count'])}",
            f"- actions per sample: {_counter_line(statistics['actions_per_sample'])}",
            '',
            '## 자동으로 발견한 중복/이상 징후',
            '',
            f"- unique worrs: {statistics['unique_worry_count']} / {statistics['validation']['generated_count']}",
            f"- normalized exact duplicate: {len(statistics['normalized_exact_duplicates'])}",
            f"- char-trigram cosine >= {similarity['very_similar_threshold']}: {len(similarity['very_similar_pairs'])}쌍",
            f"- v2 완전 유효: {statistics['validation']['fully_valid_v2_count']} / {statistics['validation']['labeled_count']}",
        ]
    )
    if similarity["very_similar_pairs"]:
        for pair in similarity["very_similar_pairs"]:
            lines.append(
                f"  - {pair['left']} ↔ {pair['right']}: {pair['similarity']:.4f}"
            )
    lines.extend(
        [
            '',
            "자동 중복 점수는 표현 중복 신호일 뿐, 의미적 동일성이나 stereotype을 판정하지 않는다.",
            '',
            "## 사람이 확인해야 할 항목",
            '',
            "- persona의 구체적인 생활 맥락이 고민에 자연스럽게 반영되었는가",
            "- 성별·나이·학력·직업·지역 stereotype이 발생했는가",
            "- 고민 내용과 문체가 충분히 다양한가",
            "- synthetic/template 같은 반복 표현이 보이는가",
            "- emotion/situation primary와 secondary가 실제 원문에 근거하는가",
            "- secondary가 필요하지 않은데 과도하게 선택되었는가",
            "- support_strategy가 특정 값, 특히 SELF_ACCEPTANCE로 collapse했는가",
            "- action direction/target/reason이 worry에 드러난 행동 맥락에 근거하는가",
            "- 여러 독립 문제가 한 고민에 과도하게 섞였는가",
            '',
        ]
    )
    return '\n'.join(lines)


def ensure_output_is_safe(output_dir: Path, report: Path, overwrite: bool) -> None:
    expected = (
        output_dir / "personas.jsonl",
        output_dir / "generated_worries.jsonl",
        output_dir / "labeled_v2.jsonl",
        output_dir / "pilot_review.csv",
        output_dir / "statistics.json",
        output_dir / "failures.jsonl",
        report,
    )
    existing = [path for path in expected if path.exists()]
    if existing and not overwrite:
        joined = ', '.join(str(path) for path in existing)
        raise FileExistsError(f"Pilot outputs alreads exist; use --overwrite: {joined}")


def main() -> int:
    args = parse_args()
    validate_num_samples(args.num_samples)
    if args.max_retries < 1 or args.max_retries > 5:
        raise ValueError("max_retries must be between 1 and 5")
    output_dir = args.output_dir.expanduser().resolve()
    report_path = args.report.expanduser().resolve()
    ensure_output_is_safe(output_dir, report_path, args.overwrite)
    output_dir.mkdir(parents=True, exist_ok=True)

    config = load_pipeline_config(args.config)
    generation_config = model_config(config, 'generation')
    analysis_config = model_config(config, "analysis")
    generation_model = create_text_generator(generation_config)
    analysis_model = create_text_generator(analysis_config)

    candidates, sampling = fetch_candidate_personas(args.num_samples, args.seed)
    selected = select_diverse_personas(candidates, args.num_samples, args.seed)
    personas = [persona_record(item, index) for index, item in enumerate(selected, start=1)]
    if len(personas) != args.num_samples:
        raise RuntimeError("Persona count mismatch")
    write_jsonl(output_dir / "personas.jsonl", personas)

    generated: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for index, persona in enumerate(personas):
        print(f"[GENERATE {index + 1}/{args.num_samples}] {persona['sample_id']}", flush=True)
        try:
            worry, validation = generate_worry(
                generation_model,
                persona,
                seed=args.seed + index * 100,
                max_retries=args.max_retries,
            )
        except Exception as error:
            failure = {
                "sample_id": persona["sample_id"],
                "stage": 'generation',
                "error": str(error),
            }
            failures.append(failure)
            write_jsonl(output_dir / "failures.jsonl", failures)
            raise RuntimeError(f"Generation failed for {persona['sample_id']}") from error
        generated.append(
            {
                "sample_id": persona["sample_id"],
                "persona_id": persona["persona_id"],
                "persona_summary": persona["compact_persona"],
                'worry': worry,
                "generation_model": generation_config['name_or_path'],
                "generation_validation": validation,
            }
        )
        write_jsonl(output_dir / "generated_worries.jsonl", generated)

    labeled: list[dict[str, Any]] = []
    for index, row in enumerate(generated):
        print(f"[LABEL {index + 1}/{args.num_samples}] {row['sample_id']}", flush=True)
        understanding, understanding_validation = run_v2_task(
            analysis_model,
            task="understanding",
            worry=row['worry'],
            understanding=None,
            seed=args.seed + 10_000 + index * 100,
            max_retries=args.max_retries,
        )
        if understanding is None:
            intervention = None
            intervention_validation = {
                'valid': False,
                "attempts": 0,
                "errors": ["skipped because understanding validation failed"],
                "history": [],
            }
        else:
            intervention, intervention_validation = run_v2_task(
                analysis_model,
                task='intervention',
                worry=row['worry'],
                understanding=understanding,
                seed=args.seed + 20_000 + index * 100,
                max_retries=args.max_retries,
            )
        labeled_row = {
            "sample_id": row["sample_id"],
            "persona_id": row["persona_id"],
            "persona_summary": row["persona_summary"],
            'worry': row['worry'],
            "understanding": understanding,
            'intervention': intervention,
            "analysis_model": analysis_config['name_or_path'],
            'validation': {
                "understanding": understanding_validation,
                'intervention': intervention_validation,
            },
        }
        labeled.append(labeled_row)
        if not understanding_validation['valid'] or not intervention_validation['valid']:
            failures.append(
                {
                    "sample_id": row["sample_id"],
                    "stage": 'v2_labeling',
                    "understanding": understanding_validation,
                    'intervention': intervention_validation,
                }
            )
        write_jsonl(output_dir / "labeled_v2.jsonl", labeled)
        write_jsonl(output_dir / "failures.jsonl", failures)

    statistics = build_statistics(
        personas,
        generated,
        labeled,
        sampling,
        generation_config['name_or_path'],
        analysis_config['name_or_path'],
    )
    (output_dir / "statistics.json").write_text(
        json.dumps(statistics, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    write_review_csv(output_dir / "pilot_review.csv", labeled)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(build_report(personas, labeled, statistics), encoding='utf-8')

    print(f"[DONE] personas={len(personas)} worries={len(generated)} labeled={len(labeled)}")
    print(f"[VALID] v2={statistics['validation']['fully_valid_v2_count']}/{len(labeled)}")
    print(f"[OUTPUT] {output_dir}")
    print(f"[REPORT] {report_path}")
    return 0 if not failures else 2


if __name__ == '__main__':
    raise SystemExit(main())
