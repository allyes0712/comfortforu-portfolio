#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_RUN_DIR = Path(
    "AI/data/experiments/nemotron_balanced_worry/age6_situation13_per100_s3407"
)
DEFAULT_OUTPUT_NAME = 'age_random_review.html'


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Render a self-contained random age-band review viewer for a completed "
            "Nemotron balanced-worry run."
        )
    )
    parser.add_argument(
        'run_dir',
        nargs='?',
        type=Path,
        default=DEFAULT_RUN_DIR,
        help=f"run directory (default: {DEFAULT_RUN_DIR})",
    )
    parser.add_argument(
        '--output',
        type=Path,
        help=f"HTML output path (default: RUN_DIR/{DEFAULT_OUTPUT_NAME})",
    )
    return parser.parse_args()


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return value


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"Expected a JSON object: {path}:{line_number}")
        rows.append(value)
    return rows


def compact_row(
    persona: dict[str, Any],
    generated: dict[str, Any],
    result: dict[str, Any] | None,
) -> dict[str, Any]:
    row = {
        key: persona.get(key)
        for key in (
            "sample_id",
            "sequence",
            "persona_id",
            "source_index",
            "age",
            "age_band",
            "sex",
            "occupation",
            "family_type",
            "marital_status",
            "education_level",
            "province",
            "district",
            "target_situation",
            "style_hint",
            "persona_summary",
        )
    }
    row.update(
        {
            'worry': generated.get('worry'),
            "generation_attempts": (generated.get('generation_validation') or {}).get(
                "attempts"
            ),
            'generation_model': generated.get('generation_model'),
            "prompt_version": generated.get("prompt_version"),
            "status": "UNLABELED",
            "emotion_primary": None,
            "emotion_secondary": None,
            "predicted_situation_primary": None,
            "predicted_situation_secondary": None,
            "primary_match": None,
            "inclusive_match": None,
            "labeling_attempts": None,
        }
    )
    if result is not None:
        row.update(
            {
                key: result.get(key)
                for key in (
                    "status",
                    "emotion_primary",
                    "emotion_secondary",
                    "predicted_situation_primary",
                    "predicted_situation_secondary",
                    "primary_match",
                    "inclusive_match",
                    "labeling_attempts",
                )
            }
        )
    return row


def build_payload(run_dir: Path) -> dict[str, Any]:
    personas = read_jsonl(run_dir / "personas.jsonl")
    generated = read_jsonl(run_dir / "generated_worries.jsonl")
    results = read_jsonl(run_dir / "all_results.jsonl")
    run_config = read_json(run_dir / "run_config.json")
    generation_state = read_json(run_dir / "generation_state.json")

    generated_by_id = {row["sample_id"]: row for row in generated}
    result_by_id = {row["sample_id"]: row for row in results}
    missing_generated = [
        row["sample_id"] for row in personas if row["sample_id"] not in generated_by_id
    ]
    if missing_generated:
        preview = ', '.join(missing_generated[:5])
        raise ValueError(
            f"{len(missing_generated)} persona rows have no generation result: {preview}"
        )

    definitions: dict[str, str] = {}
    rows: list[dict[str, Any]] = []
    for persona in personas:
        situation = str(persona["target_situation"])
        definition = str(persona["target_situation_definition"])
        existing = definitions.setdefault(situation, definition)
        if existing != definition:
            raise ValueError(f"Conflicting taxonomy definition for {situation}")
        sample_id = str(persona["sample_id"])
        rows.append(
            compact_row(
                persona,
                generated_by_id[sample_id],
                result_by_id.get(sample_id),
            )
        )

    rows.sort(key=lambda row: int(row.get("sequence") or 0))
    return {
        "meta": {
            "title": 'Nemotron 연령대별 랜덤 생성 검수',
            "dataset": run_config.get("dataset"),
            "seed": run_config.get("seed"),
            'generation_model': run_config.get('generation_model'),
            'label_model': run_config.get('label_model'),
            "schema_version": run_config.get("schema_version"),
            "prompt_version": run_config.get("prompt_version"),
            "age_bands": run_config.get("age_bands") or [],
            "situations": run_config.get("situations") or [],
            "row_count": len(rows),
            "labeled_count": len(results),
            'failed_count': generation_state.get('failed_count', 0),
            "run_status": generation_state.get("status"),
            "rendered_at": datetime.now(timezone.utc).isoformat(),
        },
        "taxonomy": definitions,
        "rows": rows,
    }


HTML_TEMPLATE = r'''<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Nemotron · 연령대별 랜덤 생성 검수</title>
  <style>
    :root {
      color-scheme: light;
      --ink: #1d2924;
      --muted: #6d7872;
      --paper: #f4f1e9;
      --card: rgba(255, 255, 255, .86);
      --line: rgba(29, 41, 36, .13);
      --green: #1f664d;
      --green-soft: #e0eee7;
      --coral: #dd7f5e;
      --coral-soft: #f7e6de;
      --blue-soft: #e5edf2;
      --amber-soft: #f5edcf;
      --shadow: 0 18px 55px rgba(42, 53, 47, .09);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      color: var(--ink);
      background:
        radial-gradient(circle at 8% 0%, rgba(221,127,94,.18), transparent 28rem),
        radial-gradient(circle at 96% 9%, rgba(67,129,101,.16), transparent 34rem),
        var(--paper);
      font-family: Pretendard, "Noto Sans KR", system-ui, sans-serif;
    }
    button, select, input { font: inherit; }
    button:focus-visible, select:focus-visible, input:focus-visible, .age-card:focus-visible {
      outline: 3px solid rgba(31,102,77,.25); outline-offset: 2px;
    }
    .shell { width: min(1240px, calc(100% - 32px)); margin: 0 auto; padding: 42px 0 80px; }
    .hero { display: grid; grid-template-columns: 1fr auto; gap: 28px; align-items: end; }
    .eyebrow { color: var(--green); font-size: 12px; font-weight: 850; letter-spacing: .16em; text-transform: uppercase; }
    h1 { margin: 10px 0 12px; font-family: Georgia, "Noto Serif KR", serif; font-size: clamp(38px, 6vw, 72px); font-weight: 500; line-height: 1; letter-spacing: -.055em; }
    .subtitle { max-width: 820px; margin: 0; color: var(--muted); line-height: 1.65; }
    .run-pill { padding: 10px 13px; border: 1px solid var(--line); border-radius: 999px; background: var(--card); color: var(--green); font-size: 13px; font-weight: 800; white-space: nowrap; }
    .metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 11px; margin: 30px 0 14px; }
    .metric, .toolbar, .age-card, .detail-card { border: 1px solid var(--line); background: var(--card); box-shadow: var(--shadow); backdrop-filter: blur(12px); }
    .metric { padding: 17px 19px; border-radius: 17px; }
    .metric-label, .section-label { color: var(--muted); font-size: 11px; font-weight: 800; letter-spacing: .08em; text-transform: uppercase; }
    .metric-value { margin-top: 6px; font-family: Georgia, serif; font-size: 25px; }
    .toolbar { display: grid; grid-template-columns: minmax(180px, .7fr) minmax(160px, .5fr) 1fr auto; gap: 10px; padding: 12px; border-radius: 17px; }
    select, input, button { min-height: 44px; border: 1px solid var(--line); border-radius: 12px; color: var(--ink); background: rgba(255,255,255,.86); }
    select, input { width: 100%; padding: 0 12px; }
    button { padding: 0 15px; cursor: pointer; font-weight: 800; }
    button.primary { border-color: var(--green); color: #fff; background: var(--green); }
    button:hover { transform: translateY(-1px); }
    .deck-head, .detail-head { display: flex; justify-content: space-between; gap: 16px; align-items: end; margin: 32px 0 12px; }
    .deck-head h2, .detail-head h2 { margin: 4px 0 0; font-family: Georgia, "Noto Serif KR", serif; font-size: 27px; font-weight: 500; }
    .deck-head p, .detail-head p { margin: 0; color: var(--muted); font-size: 13px; }
    .age-deck { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
    .age-card { min-height: 230px; padding: 19px; border-radius: 19px; cursor: pointer; transition: transform .15s ease, border-color .15s ease; }
    .age-card:hover, .age-card.active { transform: translateY(-2px); border-color: rgba(31,102,77,.48); }
    .age-top { display: flex; justify-content: space-between; gap: 10px; align-items: center; }
    .age-band { font-family: Georgia, serif; font-size: 25px; color: var(--green); }
    .sample-id { color: var(--muted); font-size: 11px; }
    .mini-demo { margin-top: 12px; color: var(--muted); font-size: 12px; line-height: 1.55; }
    .mini-worry { display: -webkit-box; overflow: hidden; margin: 15px 0 14px; font-family: Georgia, "Noto Serif KR", serif; font-size: 16px; line-height: 1.55; -webkit-box-orient: vertical; -webkit-line-clamp: 4; }
    .chips { display: flex; flex-wrap: wrap; gap: 6px; }
    .chip { display: inline-flex; align-items: center; min-height: 25px; padding: 4px 8px; border-radius: 999px; background: var(--green-soft); color: #24543f; font-size: 10px; font-weight: 800; }
    .chip.status-KEEP { background: var(--green-soft); }
    .chip.status-BOUNDARY { background: var(--amber-soft); color: #705c19; }
    .chip.status-MISMATCH { background: var(--coral-soft); color: #84462f; }
    .chip.status-UNLABELED { background: var(--blue-soft); color: #425f72; }
    .detail-empty { padding: 60px 20px; border: 1px dashed var(--line); border-radius: 20px; color: var(--muted); text-align: center; }
    .detail-grid { display: grid; grid-template-columns: minmax(0, 1.12fr) minmax(0, .88fr); gap: 13px; align-items: start; }
    .detail-card { padding: 22px; border-radius: 20px; }
    .detail-card h3 { margin: 7px 0 16px; font-family: Georgia, "Noto Serif KR", serif; font-size: 23px; font-weight: 500; }
    .demographic-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-bottom: 17px; }
    .datum { padding: 10px 11px; border-radius: 11px; background: rgba(244,241,233,.74); }
    .datum span { display: block; color: var(--muted); font-size: 10px; font-weight: 800; letter-spacing: .05em; }
    .datum strong { display: block; margin-top: 4px; font-size: 13px; overflow-wrap: anywhere; }
    .source-block, .definition, .worry-block, .label-block { white-space: pre-wrap; overflow-wrap: anywhere; }
    .source-block { max-height: 460px; overflow: auto; padding: 17px; border-radius: 14px; background: #f7f5ef; font-size: 13px; line-height: 1.72; }
    .taxonomy-name { margin: 8px 0 10px; color: var(--green); font-family: Georgia, "Noto Serif KR", serif; font-size: 28px; }
    .definition { padding: 14px; border-left: 4px solid var(--coral); border-radius: 0 12px 12px 0; background: var(--coral-soft); font-size: 13px; line-height: 1.65; }
    .style { margin-top: 13px; color: var(--muted); font-size: 12px; }
    .worry-block { margin-top: 16px; padding: 20px; border-radius: 16px; background: var(--green); color: white; font-family: Georgia, "Noto Serif KR", serif; font-size: 20px; line-height: 1.7; }
    .label-block { margin-top: 13px; padding: 15px; border-radius: 14px; background: var(--blue-soft); font-size: 13px; line-height: 1.7; }
    .label-row { display: grid; grid-template-columns: 125px 1fr; gap: 8px; }
    .label-row + .label-row { margin-top: 5px; }
    .label-key { color: var(--muted); }
    .detail-actions { display: flex; gap: 8px; flex-wrap: wrap; }
    .footnote { margin-top: 24px; color: var(--muted); font-size: 12px; line-height: 1.6; text-align: center; }
    @media (max-width: 900px) {
      .hero { grid-template-columns: 1fr; }
      .metrics { grid-template-columns: repeat(2, 1fr); }
      .toolbar { grid-template-columns: 1fr 1fr; }
      .toolbar .id-search { grid-column: 1 / -1; }
      .age-deck { grid-template-columns: repeat(2, 1fr); }
      .detail-grid { grid-template-columns: 1fr; }
    }
    @media (max-width: 600px) {
      .shell { width: min(100% - 20px, 1240px); padding-top: 26px; }
      .metrics, .toolbar, .age-deck, .demographic-grid { grid-template-columns: 1fr; }
      .toolbar .id-search { grid-column: auto; }
      .deck-head, .detail-head { align-items: flex-start; flex-direction: column; }
      .detail-actions { width: 100%; }
      .detail-actions button { flex: 1; }
    }
  </style>
</head>
<body>
  <main class="shell">
    <header class="hero">
      <div>
        <div class="eyebrow">ComfortForU · Controlled generation audit</div>
        <h1>연령대별 랜덤<br>생성 검수</h1>
        <p class="subtitle">각 연령대에서 실제 생성에 사용된 Demographic/Persona 입력, 목표 Situation taxonomy와 문체 조건, 생성 결과 및 blind-label 판정을 함께 봅니다.</p>
      </div>
      <div class="run-pill" id="runStatus"></div>
    </header>

    <section class="metrics" id="metrics"></section>

    <section class="toolbar" aria-label="표본 필터">
      <select id="situationFilter" aria-label="목표 Situation"></select>
      <select id="statusFilter" aria-label="판정 상태">
        <option value="">모든 판정</option>
        <option value="KEEP">KEEP · Primary 일치</option>
        <option value="BOUNDARY">BOUNDARY · Secondary 일치</option>
        <option value="MISMATCH">MISMATCH · 불일치</option>
        <option value="UNLABELED">UNLABELED · 라벨 실패</option>
      </select>
      <input class="id-search" id="idSearch" type="search" placeholder="sample_id 또는 persona_id로 바로 이동">
      <button class="primary" id="drawAll" type="button">6개 연령대 다시 뽑기</button>
    </section>

    <div class="deck-head">
      <div><div class="section-label">Random deck</div><h2>연령대마다 한 건씩</h2></div>
      <p id="poolSummary"></p>
    </div>
    <section class="age-deck" id="ageDeck"></section>

    <div class="detail-head">
      <div><div class="section-label">Full prompt context</div><h2>원본 생성 입력과 결과</h2></div>
      <div class="detail-actions">
        <button id="drawCurrent" type="button">이 연령대 다시 뽑기</button>
        <button id="copyWorry" type="button">고민문 복사</button>
      </div>
    </div>
    <section id="detail"></section>
    <p class="footnote" id="footnote"></p>
  </main>

  <script id="payload" type="application/json">__DATA__</script>
  <script>
    const payload = JSON.parse(document.getElementById('payload').textContent);
    const rows = payload.rows || [];
    const meta = payload.meta || {};
    const taxonomy = payload.taxonomy || {};
    const $ = id => document.getElementById(id);
    const deckRows = new Map();
    let current = null;

    const e = value => String(value ?? '')
      .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
    const present = value => value !== null && value !== undefined && value !== '';
    const display = value => present(value) ? String(value) : '—';
    const boolLabel = value => value === true ? '예' : value === false ? '아니오' : '—';

    $('runStatus').textContent = `${meta.run_status || ''} · seed ${meta.seed}`;
    $('metrics').innerHTML = [
      ['전체 생성', Number(meta.row_count || 0).toLocaleString('ko-KR')],
      ['Blind labeling', Number(meta.labeled_count || 0).toLocaleString('ko-KR')],
      ['연령대', `${(meta.age_bands || []).length}개`],
      ['Situation', `${(meta.situations || []).length}개`],
    ].map(([label, value]) => `<article class="metric"><div class="metric-label">${e(label)}</div><div class="metric-value">${e(value)}</div></article>`).join('');

    $('situationFilter').innerHTML = '<option value="">모든 목표 Situation</option>' +
      (meta.situations || Object.keys(taxonomy)).map(label => `<option value="${e(label)}">${e(label)}</option>`).join('');

    function filteredRows(ageBand = null) {
      const situation = $('situationFilter').value;
      const status = $('statusFilter').value;
      return rows.filter(row =>
        (!ageBand || row.age_band === ageBand) &&
        (!situation || row.target_situation === situation) &&
        (!status || row.status === status)
      );
    }

    function randomRow(pool, excludeId = null) {
      if (!pool.length) return null;
      const alternatives = excludeId && pool.length > 1
        ? pool.filter(row => row.sample_id !== excludeId)
        : pool;
      return alternatives[Math.floor(Math.random() * alternatives.length)];
    }

    function drawAll() {
      (meta.age_bands || []).forEach(ageBand => {
        const previous = deckRows.get(ageBand);
        deckRows.set(ageBand, randomRow(filteredRows(ageBand), previous?.sample_id));
      });
      const currentBand = current?.age_band;
      current = (currentBand && deckRows.get(currentBand)) ||
        [...deckRows.values()].find(Boolean) || null;
      renderDeck(); renderDetail(); renderPoolSummary();
    }

    function drawCurrent() {
      if (!current) return;
      const next = randomRow(filteredRows(current.age_band), current.sample_id);
      if (!next) return;
      deckRows.set(current.age_band, next);
      current = next;
      renderDeck(); renderDetail();
    }

    function renderPoolSummary() {
      const count = filteredRows().length;
      const situation = $('situationFilter').value || '전체 Situation';
      const status = $('statusFilter').value || '전체 판정';
      $('poolSummary').textContent = `${situation} · ${status} · 후보 ${count.toLocaleString('ko-KR')}건`;
    }

    function renderDeck() {
      $('ageDeck').innerHTML = (meta.age_bands || []).map(ageBand => {
        const row = deckRows.get(ageBand);
        if (!row) return `<article class="age-card"><div class="age-band">${e(ageBand)}</div><p class="mini-demo">현재 필터에 해당하는 표본이 없습니다.</p></article>`;
        const active = current?.sample_id === row.sample_id ? ' active' : '';
        return `<article class="age-card${active}" tabindex="0" role="button" data-id="${e(row.sample_id)}" aria-label="${e(ageBand)} 표본 자세히 보기">
          <div class="age-top"><strong class="age-band">${e(ageBand)}</strong><span class="sample-id">${e(row.sample_id)}</span></div>
          <div class="mini-demo">${e(row.age)}세 · ${e(display(row.sex))} · ${e(display(row.occupation))}<br>${e(display(row.district || row.province))}</div>
          <div class="mini-worry">${e(row.worry)}</div>
          <div class="chips"><span class="chip">${e(row.target_situation)}</span><span class="chip status-${e(row.status)}">${e(row.status)}</span></div>
        </article>`;
      }).join('');
      document.querySelectorAll('.age-card[data-id]').forEach(card => {
        const open = () => {
          current = rows.find(row => row.sample_id === card.dataset.id) || current;
          renderDeck(); renderDetail();
          $('detail').scrollIntoView({behavior: 'smooth', block: 'start'});
        };
        card.addEventListener('click', open);
        card.addEventListener('keydown', event => {
          if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); open(); }
        });
      });
    }

    function datum(label, value) {
      return `<div class="datum"><span>${e(label)}</span><strong>${e(display(value))}</strong></div>`;
    }

    function renderDetail() {
      if (!current) {
        $('detail').innerHTML = '<div class="detail-empty">현재 필터에 해당하는 표본이 없습니다.</div>';
        return;
      }
      const row = current;
      const definition = taxonomy[row.target_situation] || '';
      const secondarySituation = display(row.predicted_situation_secondary);
      const secondaryEmotion = display(row.emotion_secondary);
      $('detail').innerHTML = `<div class="detail-grid">
        <article class="detail-card">
          <div class="section-label">Demographic · source persona</div>
          <h3>${e(row.sample_id)} · ${e(row.persona_id)}</h3>
          <div class="demographic-grid">
            ${datum('연령대 / 연령', `${row.age_band} / ${row.age}세`)}
            ${datum('성별', row.sex)}
            ${datum('직업', row.occupation)}
            ${datum('가족형태', row.family_type)}
            ${datum('혼인상태', row.marital_status)}
            ${datum('학력', row.education_level)}
            ${datum('지역', row.district || row.province)}
            ${datum('Nemotron source index', row.source_index)}
          </div>
          <div class="section-label">생성 프롬프트에 들어간 Persona 원문</div>
          <div class="source-block">${e(row.persona_summary)}</div>
        </article>

        <div>
          <article class="detail-card">
            <div class="section-label">Target taxonomy · generation condition</div>
            <div class="taxonomy-name">${e(row.target_situation)}</div>
            <div class="definition">${e(definition)}</div>
            <div class="style"><strong>문체 조건</strong> · ${e(row.style_hint)}</div>
            <div class="style"><strong>생성 모델</strong> · ${e(row.generation_model)} · ${e(row.generation_attempts)}회 시도</div>
          </article>

          <article class="detail-card" style="margin-top:13px">
            <div class="section-label">Generated worry</div>
            <div class="worry-block">${e(row.worry)}</div>
            <div class="label-block">
              <div class="label-row"><span class="label-key">판정</span><strong>${e(row.status)}</strong></div>
              <div class="label-row"><span class="label-key">Situation P / S</span><strong>${e(display(row.predicted_situation_primary))} / ${e(secondarySituation)}</strong></div>
              <div class="label-row"><span class="label-key">Emotion P / S</span><strong>${e(display(row.emotion_primary))} / ${e(secondaryEmotion)}</strong></div>
              <div class="label-row"><span class="label-key">Primary 일치</span><strong>${e(boolLabel(row.primary_match))}</strong></div>
              <div class="label-row"><span class="label-key">Inclusive 일치</span><strong>${e(boolLabel(row.inclusive_match))}</strong></div>
            </div>
          </article>
        </div>
      </div>`;
    }

    function openById() {
      const query = $('idSearch').value.trim().toLowerCase();
      if (!query) return;
      const found = rows.find(row =>
        String(row.sample_id).toLowerCase() === query ||
        String(row.persona_id).toLowerCase() === query
      );
      if (!found) { $('idSearch').setCustomValidity('일치하는 sample_id/persona_id가 없습니다.'); $('idSearch').reportValidity(); return; }
      $('idSearch').setCustomValidity('');
      deckRows.set(found.age_band, found); current = found;
      renderDeck(); renderDetail();
      $('detail').scrollIntoView({behavior: 'smooth', block: 'start'});
    }

    async function copyText(text) {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        return;
      }
      const textarea = document.createElement('textarea');
      textarea.value = text;
      textarea.style.position = 'fixed';
      textarea.style.opacity = '0';
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand('copy');
      textarea.remove();
    }

    $('drawAll').addEventListener('click', drawAll);
    $('drawCurrent').addEventListener('click', drawCurrent);
    $('copyWorry').addEventListener('click', async () => {
      if (!current) return;
      await copyText(current.worry || '');
      const original = $('copyWorry').textContent;
      $('copyWorry').textContent = '복사됨';
      setTimeout(() => $('copyWorry').textContent = original, 900);
    });
    ['situationFilter', 'statusFilter'].forEach(id => $(id).addEventListener('change', drawAll));
    $('idSearch').addEventListener('input', () => $('idSearch').setCustomValidity(''));
    $('idSearch').addEventListener('keydown', event => { if (event.key === 'Enter') openById(); });

    $('footnote').textContent = `${meta.dataset} · ${meta.generation_model} 생성 / ${meta.label_model} blind labeling · schema ${meta.schema_version} · prompt ${meta.prompt_version} · 렌더링 ${new Date(meta.rendered_at).toLocaleString('ko-KR')}`;
    drawAll();
  </script>
</body>
</html>
'''


def render_html(output: Path, payload: dict[str, Any]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ':')).replace(
        '</', '<\\/'
    )
    output.write_text(HTML_TEMPLATE.replace("__DATA__", data), encoding='utf-8')


def main() -> None:
    args = parse_args()
    run_dir = args.run_dir.resolve()
    output = args.output.resolve() if args.output else run_dir / DEFAULT_OUTPUT_NAME
    payload = build_payload(run_dir)
    render_html(output, payload)
    print(f"[DONE] rows={len(payload['rows'])} output={output}")


if __name__ == '__main__':
    main()
