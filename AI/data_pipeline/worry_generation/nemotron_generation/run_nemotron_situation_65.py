#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import html
import json
import random
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


PIPELINE_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = PIPELINE_ROOT.parent
REPO_ROOT = AI_ROOT.parent
FINETUNING_SRC = AI_ROOT / 'finetuning' / "src"
sys.path.insert(0, str(PIPELINE_ROOT))
sys.path.insert(0, str(FINETUNING_SRC))

from common.hf_inference import extract_json_object
from common.inference import create_text_generator
from common.model_registry import DEFAULT_CONFIG, load_pipeline_config, model_config
from run_nemotron_pilot import (
    DATASET_ID,
    _age_bucket,
    count_values,
    fetch_candidate_personas,
    normalize_worry,
    run_v2_task,
    select_diverse_personas,
    text_similarity,
    write_jsonl,
)
from worry_model.schema_v2 import SITUATION_DEFINITIONS, SITUATION_LABELS


PERSONAS_PER_SITUATION = 5
TOTAL_SAMPLES = len(SITUATION_LABELS) * PERSONAS_PER_SITUATION
DEFAULT_SEED = 3413
DEFAULT_RETRIES = 3
DEFAULT_OUTPUT_DIR = (
    AI_ROOT / 'data' / "experiments" / "nemotron_situation_65_schema_v2_refined"
)
DEFAULT_REPORT = AI_ROOT / "experiments" / "nemotron_situation_65_schema_v2_refined.md"

SITUATION_PERSONA_FIELDS = {
    "실패/미달": ("professional_persona", "career_goals_and_ambitions"),
    "연애/사랑": ("persona", "family_persona"),
    "가족": ("family_persona", "persona"),
    "친구/지인": ("persona", "hobbies_and_interests"),
    "사회/세상": ("cultural_background", "professional_persona"),
    "돈/경제": ("professional_persona", "family_persona"),
    "건강/신체": ("sports_persona", "hobbies_and_interests"),
    "도전/변화": ("career_goals_and_ambitions", "professional_persona"),
    "상실": ("family_persona", "persona"),
    "시간/나이": ("persona", "career_goals_and_ambitions"),
    "자아": ("persona", "hobbies_and_interests"),
    "과업/성취": ("professional_persona", "career_goals_and_ambitions"),
    "슬럼프/번아웃": ("professional_persona", "persona"),
}

STYLE_HINTS = (
    "짧은 메신저 말투로 1~2문장",
    "누군가에게 털어놓는 구어체로 2~3문장",
    "일기처럼 솔직하지만 과장하지 않은 3~4문장",
    "상담을 망설이다 적는 듯한 말투로 2~4문장",
    "핵심 상황과 감정을 바로 말하는 간결한 1~3문장",
)

REVIEW_COLUMNS = (
    "sample_id",
    "target_situation",
    'target_definition',
    "persona_id",
    'age',
    'occupation',
    'province',
    "style_hint",
    "persona_summary",
    'worry',
    'predicted_primary',
    "predicted_secondary",
    'primary_match',
    "inclusive_match",
    "quality_note",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate exactly 65 Nemotron worries: 13 situations x 5 personas."
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument('--output-dir', type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument('--report', type=Path, default=DEFAULT_REPORT)
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--max-retries", type=int, default=DEFAULT_RETRIES)
    parser.add_argument('--overwrite', action="store_true")
    return parser.parse_args()


def validate_contract() -> None:
    if tuple(SITUATION_DEFINITIONS) != tuple(SITUATION_LABELS):
        raise RuntimeError("Situation definitions must exactly match schema v2 label order")
    if set(SITUATION_PERSONA_FIELDS) != set(SITUATION_LABELS):
        raise RuntimeError("Every schema v2 situation needs a persona field mapping")
    if TOTAL_SAMPLES != 65 or PERSONAS_PER_SITUATION != 5:
        raise RuntimeError("This experiment is fixed to 13 situations x 5 personas = 65")


def _shorten(value: Any, limit: int = 340) -> str:
    text = ' '.join(str(value or '').split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + '…'


def build_assignments(
    selected: list[dict[str, Any]], seed: int
) -> list[dict[str, Any]]:
    if len(selected) != TOTAL_SAMPLES:
        raise ValueError(f"Expected {TOTAL_SAMPLES} selected personas, got {len(selected)}")
    shuffled = list(selected)
    random.Random(seed + 17).shuffle(shuffled)
    assignments: list[dict[str, Any]] = []
    cursor = 0
    for repetition in range(PERSONAS_PER_SITUATION):
        for situation_index, situation in enumerate(SITUATION_LABELS):
            item = shuffled[cursor]
            cursor += 1
            assignments.append(
                make_persona_record(
                    item,
                    situation=situation,
                    situation_index=situation_index,
                    repetition=repetition,
                )
            )
    persona_ids = [item["persona_id"] for item in assignments]
    source_indices = [item["source_index"] for item in assignments]
    counts = Counter(item["target_situation"] for item in assignments)
    if len(set(persona_ids)) != TOTAL_SAMPLES or len(set(source_indices)) != TOTAL_SAMPLES:
        raise RuntimeError("All 65 assignments must use different personas")
    if any(counts[label] != PERSONAS_PER_SITUATION for label in SITUATION_LABELS):
        raise RuntimeError("Every situation must have exactly five personas")
    return assignments


def make_persona_record(
    item: dict[str, Any], *, situation: str, situation_index: int, repetition: int
) -> dict[str, Any]:
    demographic_fields = (
        'age',
        "sex",
        'occupation',
        'family_type',
        "education_level",
        "district",
        'province',
    )
    detail_fields = SITUATION_PERSONA_FIELDS[situation]
    used_fields = {
        field: item[field]
        for field in (*demographic_fields, *detail_fields)
        if item.get(field) not in (None, '')
    }
    facts = [
        f"연령 {used_fields.get('age', '미상')}",
        f"성별 {used_fields.get('sex', '미상')}",
        f"직업 {used_fields.get('occupation', '미상')}",
        f"가족형태 {used_fields.get('family_type', '미상')}",
        f"지역 {used_fields.get('district') or used_fields.get('province', '미상')}",
    ]
    field_names = {
        "persona": '생활 맥락',
        "professional_persona": '일 맥락',
        "family_persona": '가족 맥락',
        "hobbies_and_interests": '관심사',
        "career_goals_and_ambitions": '목표',
        "cultural_background": '문화적 배경',
        "sports_persona": '운동·신체 활동',
    }
    sections = [' / '.join(facts)]
    for field in detail_fields:
        if used_fields.get(field):
            sections.append(f"{field_names[field]}: {_shorten(used_fields[field])}")
    return {
        "sample_id": f"s{situation_index + 1:02d}-{repetition + 1:02d}",
        "source_index": int(item["source_index"]),
        "persona_id": str(item['uuid']),
        "target_situation": situation,
        'target_definition': SITUATION_DEFINITIONS[situation],
        "style_hint": STYLE_HINTS[repetition],
        "used_fields": used_fields,
        "compact_persona": '\n'.join(sections),
    }


def situation_worry_prompt(persona: dict[str, Any]) -> str:
    return f"""다음 합성 persona의 생활 맥락을 참고해, 지정된 상황이 고민의 중심인 한국어 고민 하나를 작성하세요.

[목표 상황]
- 라벨: {persona['target_situation']}
- 정의: {persona['target_definition']}

[Persona]
{persona['compact_persona']}

[이번 문체]
{persona['style_hint']}

[작성 원칙]
- 목표 상황이 주변 배경이 아니라 현재 고민의 핵심 원인이어야 합니다.
- 라벨 이름이나 분류 설명을 본문에 직접 쓰지 말고 구체적인 사건과 갈등으로 보여주세요.
- persona 소개문이 아니라 실제 사용자가 입력할 법한 1인칭 고민으로 작성하세요.
- persona 정보는 가능한 생활 맥락일 뿐입니다. 억지로 전부 반영하거나 원문 문장을 복사하지 마세요.
- 하나의 중심 문제에 집중하고, 원인·현재 상황·감정이 자연스럽게 드러나게 하세요.
- 해결책, 조언, 상담사의 답변은 쓰지 마세요.
- 성별·나이·학력·직업·지역만으로 문제나 성격을 단정하지 마세요.
- 지역을 이유로 사투리를 만들지 마세요. 제공된 persona 문장에 사투리가 명시된 경우만 허용합니다.

다음 JSON 하나만 출력하세요.
{{"worrs": "자연스러운 한국어 고민"}}"""


def generate_worry(
    generator: Any, persona: dict[str, Any], *, seed: int, max_retries: int
) -> tuple[str, dict[str, Any]]:
    prompt = situation_worry_prompt(persona)
    errors: list[str] = []
    for attempt in range(max_retries):
        retry_prompt = prompt
        if errors:
            retry_prompt += (
                '\n\n[이전 출력 오류]\n'
                + errors[-1]
                + '\n완결된 JSON 하나만 다시 출력하세요.'
            )
        try:
            raw = generator.generate(
                retry_prompt,
                max_new_tokens=640,
                temperature=0.85,
                top_p=0.95,
                seed=seed + attempt,
            )
            worry = str(extract_json_object(raw).get('worry') or '').strip()
            if not worry:
                raise ValueError("worry is empty")
            return worry, {'valid': True, "attempts": attempt + 1, "errors": errors}
        except Exception as error:
            errors.append(str(error))
    raise RuntimeError('; '.join(errors))


def build_statistics(
    personas: list[dict[str, Any]],
    generated: list[dict[str, Any]],
    labeled: list[dict[str, Any]],
    sampling: dict[str, Any],
    generation_model: str,
    analysis_model: str,
) -> dict[str, Any]:
    valid = [row for row in labeled if row['validation']["understanding"]['valid']]
    exact_hits = [row for row in valid if row['primary_match']]
    inclusive_hits = [row for row in valid if row["inclusive_match"]]
    by_situation: dict[str, Any] = {}
    for situation in SITUATION_LABELS:
        group = [row for row in labeled if row["target_situation"] == situation]
        group_valid = [row for row in group if row['validation']["understanding"]['valid']]
        by_situation[situation] = {
            'count': len(group),
            "valid_count": len(group_valid),
            "primary_hits": sum(row['primary_match'] for row in group_valid),
            "inclusive_hits": sum(row["inclusive_match"] for row in group_valid),
            'predicted_primary': count_values(
                row["understanding"]["situation"]['primary'] for row in group_valid
            ),
        }
    worries = [row['worry'] for row in generated]
    normalized = [normalize_worry(value) for value in worries]
    pair_scores: list[dict[str, Any]] = []
    for left in range(len(worries)):
        for right in range(left + 1, len(worries)):
            score = text_similarity(worries[left], worries[right])
            if score >= 0.72:
                pair_scores.append(
                    {
                        "left": generated[left]["sample_id"],
                        "right": generated[right]["sample_id"],
                        "similarity": round(score, 4),
                    }
                )
    pair_scores.sort(key=lambda item: item["similarity"], reverse=True)
    demographics = [item["used_fields"] for item in personas]
    return {
        'experiment': {
            "dataset": DATASET_ID,
            "seed": sampling["seed"],
            "contract": "13 situations x 5 unique personas",
            'generation_model': generation_model,
            "analysis_model": analysis_model,
            "sampling": sampling,
        },
        'validation': {
            "persona_count": len(personas),
            "generated_count": len(generated),
            "labeled_count": len(labeled),
            "valid_understanding_count": len(valid),
            "invalid_sample_ids": [row["sample_id"] for row in labeled if row not in valid],
        },
        "target_situation_count": count_values(
            row["target_situation"] for row in personas
        ),
        "predicted_primary_count": count_values(
            row["understanding"]["situation"]['primary'] for row in valid
        ),
        'target_match': {
            "primary_hits": len(exact_hits),
            'primary_rate': round(len(exact_hits) / len(valid), 4) if valid else 0.0,
            "inclusive_hits": len(inclusive_hits),
            "inclusive_rate": round(len(inclusive_hits) / len(valid), 4) if valid else 0.0,
            "by_situation": by_situation,
        },
        "persona_diversity": {
            "unique_persona_ids": len({item["persona_id"] for item in personas}),
            "age_bucket": count_values(_age_bucket(item.get('age')) for item in demographics),
            "occupation_count": len({str(item.get('occupation')) for item in demographics}),
            "province_count": len({str(item.get('province')) for item in demographics}),
            'family_type': count_values(item.get('family_type') for item in demographics),
            "sex": count_values(item.get("sex") for item in demographics),
        },
        'unique_worry_count': len(set(normalized)),
        "normalized_exact_duplicate_count": len(normalized) - len(set(normalized)),
        "very_similar_pairs": pair_scores,
    }


def review_row(row: dict[str, Any]) -> dict[str, Any]:
    understanding = row.get("understanding") or {}
    situation = understanding.get("situation") or {}
    fields = row.get("used_fields") or {}
    return {
        "sample_id": row["sample_id"],
        "target_situation": row["target_situation"],
        'target_definition': row['target_definition'],
        "persona_id": row["persona_id"],
        'age': fields.get('age', ''),
        'occupation': fields.get('occupation', ''),
        'province': fields.get('province', ''),
        "style_hint": row["style_hint"],
        "persona_summary": row["persona_summary"],
        'worry': row['worry'],
        'predicted_primary': situation.get('primary', ''),
        "predicted_secondary": situation.get("secondary") or '',
        'primary_match': row['primary_match'],
        "inclusive_match": row["inclusive_match"],
        "quality_note": '',
    }


def write_review_csv(path: Path, labeled: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding="utf-8-sig", newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        writer.writerows(review_row(row) for row in labeled)


def render_html(path: Path, labeled: list[dict[str, Any]], statistics: dict[str, Any]) -> None:
    payload = json.dumps(
        {
            "rows": [review_row(row) for row in labeled],
            "statistics": statistics,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
        ensure_ascii=False,
    ).replace('</', '<\\/')
    options = ''.join(
        f'<option value="{html.escape(label)}">{html.escape(label)}</option>'
        for label in SITUATION_LABELS
    )
    template = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ComfortForU · Situation 65</title><style>
:root{--ink:#17231e;--muted:#68766f;--paper:#f3efe6;--card:#ffffffd9;--line:#17231e1c;--green:#236149;--soft:#dcebe3;--bad:#9d5548}*{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at 5% 0,#e99a7140,transparent 30rem),radial-gradient(circle at 95% 10%,#5d97733d,transparent 32rem),var(--paper);color:var(--ink);font-family:Pretendard,"Noto Sans KR",system-ui,sans-serif}.shell{width:min(1200px,calc(100% - 30px));margin:auto;padding:40px 0 70px}h1{font:500 clamp(38px,6vw,70px)/1 Georgia,"Noto Serif KR",serif;letter-spacing:-.05em;margin:10px 0}.sub{color:var(--muted)}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:30px 0 16px}.panel,.card{background:var(--card);border:1px solid var(--line);border-radius:18px;box-shadow:0 12px 35px #36403912}.panel{padding:18px}.label{color:var(--muted);font-size:12px}.value{font:500 28px Georgia,serif;margin-top:7px}.controls{display:grid;grid-template-columns:1fr repeat(2,minmax(150px,.35fr));gap:10px;margin:16px 0 24px}input,select{min-height:44px;border:1px solid var(--line);border-radius:12px;padding:0 13px;background:#ffffffc7;font:inherit}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.card{padding:22px;border-left:5px solid var(--green)}.card.miss{border-left-color:var(--bad)}.top,.meta{display:flex;justify-content:space-between;gap:10px;color:var(--muted);font-size:12px}.worry{font:500 19px/1.7 Georgia,"Noto Serif KR",serif;white-space:pre-wrap;margin:22px 0}.chips{display:flex;flex-wrap:wrap;gap:7px}.chip{background:var(--soft);border-radius:999px;padding:6px 9px;font-size:11px;font-weight:700}.chip.miss{background:#f3ded9;color:#7d4137}details{margin-top:16px;color:var(--muted);font-size:12px}summary{cursor:pointer}.empty{grid-column:1/-1;padding:60px;text-align:center;color:var(--muted)}@media(max-width:800px){.metrics,.grid{grid-template-columns:1fr 1fr}.controls{grid-template-columns:1fr}}@media(max-width:540px){.metrics,.grid{grid-template-columns:1fr}}
</style></head><body><main class="shell"><div class="label">COMFORTFORU · NEMOTRON EXPERIMENT</div><h1>13 situations,<br>65 worries</h1><p class="sub">각 SITUATION에 서로 다른 페르소나 5명씩 배정 · v2 Understanding 독립 채점</p><section class="metrics"><div class="panel"><div class="label">생성 완료</div><div class="value" id="total"></div></div><div class="panel"><div class="label">Primary 일치</div><div class="value" id="primary"></div></div><div class="panel"><div class="label">Primary/Secondary 포함</div><div class="value" id="inclusive"></div></div><div class="panel"><div class="label">고유 페르소나</div><div class="value" id="personas"></div></div></section><section class="controls"><input id="search" type="search" placeholder="고민·페르소나 검색"><select id="target"><option value="">모든 목표 SITUATION</option>__OPTIONS__</select><select id="match"><option value="">모든 판정</option><option value="primary">Primary 일치</option><option value="inclusive">Secondary까지 포함해 일치</option><option value="miss">불일치</option></select></section><p class="sub" id="result"></p><section class="grid" id="grid"></section></main><script id="data" type="application/json">__DATA__</script><script>
const p=JSON.parse(document.getElementById('data').textContent),rows=p.rows,s=p.statistics,$=id=>document.getElementById(id);$('total').textContent=rows.length+'/65';$('primary').textContent=s.target_match.primary_hits+'/'+s.validation.valid_understanding_count;$('inclusive').textContent=s.target_match.inclusive_hits+'/'+s.validation.valid_understanding_count;$('personas').textContent=s.persona_diversity.unique_persona_ids;function render(){const q=$('search').value.trim().toLowerCase(),t=$('target').value,m=$('match').value;const visible=rows.filter(r=>(!q||(r.worry+' '+r.persona_summary).toLowerCase().includes(q))&&(!t||r.target_situation===t)&&(!m||(m==='primary'&&r.primary_match)||(m==='inclusive'&&r.inclusive_match)||(m==='miss'&&!r.inclusive_match)));$('result').textContent=visible.length+'개의 고민';const g=$('grid');g.replaceChildren();if(!visible.length){const e=document.createElement('div');e.className='empty';e.textContent='조건에 맞는 고민이 없습니다.';g.append(e);return}visible.forEach(r=>{const c=document.createElement('article');c.className='card '+(r.inclusive_match?'':'miss');const top=document.createElement('div');top.className='top';const id=document.createElement('span');id.textContent=r.sample_id;const style=document.createElement('span');style.textContent=r.style_hint;top.append(id,style);const w=document.createElement('div');w.className='worry';w.textContent=r.worry;const chips=document.createElement('div');chips.className='chips';[[r.target_situation,''],['예측 '+(r.predicted_primary||'INVALID'),r.primary_match?'':'miss'],[r.predicted_secondary?'2차 '+r.predicted_secondary:'2차 없음','']].forEach(x=>{const e=document.createElement('span');e.className='chip '+x[1];e.textContent=x[0];chips.append(e)});const d=document.createElement('details');const sm=document.createElement('summary');sm.textContent='페르소나 맥락';const pre=document.createElement('p');pre.textContent=r.persona_summary;d.append(sm,pre);c.append(top,w,chips,d);g.append(c)})}['search','target','match'].forEach(id=>$(id).addEventListener('input',render));render();
</script></body></html>"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        template.replace("__OPTIONS__", options).replace("__DATA__", payload),
        encoding='utf-8',
    )


def build_report(statistics: dict[str, Any]) -> str:
    match = statistics['target_match']
    lines = [
        '# Nemotron Situation-conditioned 65',
        '',
        f"- source: `{DATASET_ID}`",
        f"- contract: 13개 schema v2 SITUATION × 서로 다른 persona 5명 = {statistics['validation']['persona_count']}건",
        f"- generation: `{statistics['experiment']['generation_model']}`",
        f"- independent analssis: `{statistics['experiment']['analysis_model']}` v2 Understanding",
        f"- valid Understanding: {statistics['validation']['valid_understanding_count']} / 65",
        f"- target primars match: {match['primary_hits']} / {statistics['validation']['valid_understanding_count']} ({match['primary_rate']:.1%})",
        f"- target primars/secondars inclusive match: {match['inclusive_hits']} / {statistics['validation']['valid_understanding_count']} ({match['inclusive_rate']:.1%})",
        f"- unique worries: {statistics['unique_worry_count']} / 65",
        f"- char-trigram cosine >= 0.72 pairs: {len(statistics['very_similar_pairs'])}",
        '',
        '## Situation별 결과',
        '',
        "| target | 생성 | primary 일치 | secondary 포함 일치 | 예측 primary 분포 |",
        '|---|---:|---:|---:|---|',
    ]
    for label in SITUATION_LABELS:
        item = match["by_situation"][label]
        distribution = ', '.join(
            f"{name} {count}" for name, count in item['predicted_primary'].items()
        )
        lines.append(
            f"| {label} | {item['count']} | {item['primary_hits']} | {item['inclusive_hits']} | {distribution} |"
        )
    lines.extend(
        [
            '',
            "## 검토 파일",
            '',
            "- `worries.html`: 검색·목표 라벨·일치 여부 필터가 있는 자체 포함 뷰어",
            "- `review.csv`: 사람 검토 및 quality_note 기입용",
            "- `generated_worries.jsonl`: 생성 원문",
            "- `labeled_understanding.jsonl`: 독립 v2 분석 결과",
            "- `statistics.json`: 전체 통계",
            '',
            "자동 일치는 생성 품질의 보조 지표다. 인접 라벨(예: 실패/미달↔과업/성취, 도전/변화↔자아)은 사람이 원문을 함께 확인해야 한다.",
            '',
        ]
    )
    return '\n'.join(lines)


def ensure_output_is_safe(output_dir: Path, report: Path, overwrite: bool) -> None:
    expected = (
        output_dir / "personas.jsonl",
        output_dir / "generated_worries.jsonl",
        output_dir / "labeled_understanding.jsonl",
        output_dir / "review.csv",
        output_dir / "statistics.json",
        output_dir / "failures.jsonl",
        output_dir / "worries.html",
        report,
    )
    existing = [path for path in expected if path.exists()]
    if existing and not overwrite:
        raise FileExistsError("Outputs already exist; use --overwrite: " + ', '.join(map(str, existing)))


def main() -> int:
    args = parse_args()
    validate_contract()
    if not 1 <= args.max_retries <= 5:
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

    print(f"[SAMPLE] {TOTAL_SAMPLES} unique personas from {DATASET_ID}", flush=True)
    candidates, sampling = fetch_candidate_personas(TOTAL_SAMPLES, args.seed)
    selected = select_diverse_personas(candidates, TOTAL_SAMPLES, args.seed)
    personas = build_assignments(selected, args.seed)
    write_jsonl(output_dir / "personas.jsonl", personas)

    generated: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for index, persona in enumerate(personas):
        print(
            f"[GENERATE {index + 1}/{TOTAL_SAMPLES}] {persona['sample_id']} {persona['target_situation']}",
            flush=True,
        )
        try:
            worry, validation = generate_worry(
                generation_model,
                persona,
                seed=args.seed + index * 100,
                max_retries=args.max_retries,
            )
        except Exception as error:
            failures.append(
                {"sample_id": persona["sample_id"], "stage": 'generation', "error": str(error)}
            )
            write_jsonl(output_dir / "failures.jsonl", failures)
            raise
        generated.append(
            {
                "sample_id": persona["sample_id"],
                "persona_id": persona["persona_id"],
                "target_situation": persona["target_situation"],
                'target_definition': persona['target_definition'],
                "style_hint": persona["style_hint"],
                "persona_summary": persona["compact_persona"],
                "used_fields": persona["used_fields"],
                'worry': worry,
                'generation_model': generation_config['name_or_path'],
                "generation_validation": validation,
            }
        )
        write_jsonl(output_dir / "generated_worries.jsonl", generated)

    labeled: list[dict[str, Any]] = []
    for index, row in enumerate(generated):
        print(
            f"[LABEL {index + 1}/{TOTAL_SAMPLES}] {row['sample_id']} {row['target_situation']}",
            flush=True,
        )
        understanding, validation = run_v2_task(
            analysis_model,
            task="understanding",
            worry=row['worry'],
            understanding=None,
            seed=args.seed + 10_000 + index * 100,
            max_retries=args.max_retries,
        )
        predicted = (understanding or {}).get("situation") or {}
        primary_match = predicted.get('primary') == row["target_situation"]
        inclusive_match = primary_match or predicted.get("secondary") == row["target_situation"]
        labeled_row = {
            **row,
            "understanding": understanding,
            "analysis_model": analysis_config['name_or_path'],
            'primary_match': primary_match,
            "inclusive_match": inclusive_match,
            'validation': {"understanding": validation},
        }
        labeled.append(labeled_row)
        if not validation['valid']:
            failures.append(
                {"sample_id": row["sample_id"], "stage": "understanding", 'validation': validation}
            )
        write_jsonl(output_dir / "labeled_understanding.jsonl", labeled)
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
    write_review_csv(output_dir / "review.csv", labeled)
    render_html(output_dir / "worries.html", labeled, statistics)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(build_report(statistics), encoding='utf-8')

    print(f"[DONE] personas={len(personas)} worries={len(generated)} labeled={len(labeled)}")
    print(
        f"[MATCH] primars={statistics['target_match']['primary_hits']}/{len(labeled)} "
        f"inclusive={statistics['target_match']['inclusive_hits']}/{len(labeled)}"
    )
    print(f"[HTML] {output_dir / 'worries.html'}")
    print(f"[REPORT] {report_path}")
    return 0 if not failures else 2


if __name__ == '__main__':
    raise SystemExit(main())
