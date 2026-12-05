from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


HTML_TEMPLATE = """<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>ComfortForU · 생성 고민 뷰어</title>
  <style>
    :root {
      color-scheme: light;
      --ink: #15221d;
      --muted: #66736d;
      --paper: #f4f0e7;
      --card: rgba(255, 255, 255, .82);
      --line: rgba(21, 34, 29, .11);
      --green: #22634b;
      --green-soft: #dcebe3;
      --peach: #e99a71;
      --shadow: 0 18px 55px rgba(54, 64, 57, .10);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      color: var(--ink);
      background:
        radial-gradient(circle at 10% 0%, rgba(233,154,113,.22), transparent 29rem),
        radial-gradient(circle at 95% 16%, rgba(83,143,112,.18), transparent 33rem),
        var(--paper);
      font-family: Pretendard, "Noto Sans KR", system-ui, sans-serif;
    }
    .shell { width: min(1180px, calc(100% - 32px)); margin: 0 auto; padding: 42px 0 72px; }
    .hero { display: grid; grid-template-columns: 1fr auto; gap: 28px; align-items: end; }
    .eyebrow { color: var(--green); font-size: 12px; font-weight: 800; letter-spacing: .16em; text-transform: uppercase; }
    h1 { max-width: 760px; margin: 10px 0 8px; font-family: Georgia, "Noto Serif KR", serif; font-size: clamp(38px, 6vw, 72px); font-weight: 500; line-height: .98; letter-spacing: -.055em; }
    .subtitle { margin: 0; color: var(--muted); font-size: 15px; }
    .status { display: flex; align-items: center; gap: 9px; color: var(--green); font-weight: 750; }
    .status-dot { width: 10px; height: 10px; border-radius: 50%; background: var(--peach); box-shadow: 0 0 0 7px rgba(233,154,113,.15); }
    .status.running .status-dot { animation: pulse 1.8s infinite; }
    @keyframes pulse { 50% { box-shadow: 0 0 0 12px rgba(233,154,113,0); } }
    .overview { display: grid; grid-template-columns: 1.15fr repeat(3, .7fr); gap: 12px; margin: 34px 0 16px; }
    .panel { padding: 18px 20px; border: 1px solid var(--line); border-radius: 18px; background: var(--card); box-shadow: var(--shadow); backdrop-filter: blur(14px); }
    .metric-label { color: var(--muted); font-size: 12px; }
    .metric-value { margin-top: 7px; font-family: Georgia, serif; font-size: 28px; line-height: 1; }
    .progress-track { height: 10px; margin-top: 15px; overflow: hidden; border-radius: 999px; background: #e4e1d8; }
    .progress-fill { height: 100%; border-radius: inherit; background: linear-gradient(90deg, var(--green), #5c9478); transition: width .4s ease; }
    .controls { display: grid; grid-template-columns: minmax(240px, 1fr) repeat(3, minmax(140px, .4fr)) auto; gap: 10px; margin: 16px 0 24px; }
    input, select, button { width: 100%; min-height: 44px; padding: 0 13px; border: 1px solid var(--line); border-radius: 12px; color: var(--ink); background: rgba(255,255,255,.74); font: inherit; }
    button { width: auto; cursor: pointer; font-weight: 700; }
    .auto { display: inline-flex; align-items: center; gap: 8px; padding: 0 12px; white-space: nowrap; color: var(--muted); font-size: 13px; }
    .auto input { width: 16px; min-height: 0; accent-color: var(--green); }
    .results-head { display: flex; justify-content: space-between; gap: 16px; align-items: baseline; margin-bottom: 12px; }
    .results-head strong { font-size: 18px; }
    .results-head span { color: var(--muted); font-size: 13px; }
    .grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
    .worry-card { position: relative; min-height: 226px; padding: 22px; overflow: hidden; border: 1px solid var(--line); border-radius: 20px; background: var(--card); box-shadow: 0 8px 30px rgba(54,64,57,.07); }
    .worry-card::before { content: ""; position: absolute; inset: 0 auto 0 0; width: 4px; background: var(--accent, var(--green)); }
    .card-top { display: flex; justify-content: space-between; gap: 12px; color: var(--muted); font-size: 12px; }
    .worry { margin: 24px 0 20px; font-family: Georgia, "Noto Serif KR", serif; font-size: 20px; line-height: 1.65; letter-spacing: -.018em; white-space: pre-wrap; }
    .chips { display: flex; flex-wrap: wrap; gap: 7px; }
    .chip { padding: 6px 9px; border-radius: 999px; background: var(--green-soft); color: #24513f; font-size: 11px; font-weight: 700; }
    .empty { grid-column: 1 / -1; padding: 70px 20px; border: 1px dashed var(--line); border-radius: 20px; text-align: center; color: var(--muted); }
    footer { margin-top: 28px; color: var(--muted); font-size: 12px; text-align: center; }
    @media (max-width: 840px) {
      .hero { grid-template-columns: 1fr; }
      .overview { grid-template-columns: repeat(2, 1fr); }
      .controls { grid-template-columns: 1fr 1fr; }
      .controls input:first-child { grid-column: 1 / -1; }
      .grid { grid-template-columns: 1fr; }
    }
    @media (max-width: 520px) { .overview, .controls { grid-template-columns: 1fr; } .controls input:first-child { grid-column: auto; } }
  </style>
</head>
<body>
  <main class="shell">
    <header class="hero">
      <div>
        <div class="eyebrow">ComfortForU · Synthetic Dataset</div>
        <h1>생성된 고민을<br>한눈에 살펴보기</h1>
        <p class="subtitle" id="modelLine"></p>
      </div>
      <div class="status" id="status"><span class="status-dot"></span><span id="statusText"></span></div>
    </header>

    <section class="overview">
      <div class="panel">
        <div class="metric-label">전체 진행률</div>
        <div class="metric-value"><span id="count">0</span> <small id="target"></small></div>
        <div class="progress-track"><div class="progress-fill" id="progress"></div></div>
      </div>
      <div class="panel"><div class="metric-label">페르소나</div><div class="metric-value" id="personaCount">0</div></div>
      <div class="panel"><div class="metric-label">감정 라벨</div><div class="metric-value" id="emotionCount">0</div></div>
      <div class="panel"><div class="metric-label">마지막 저장</div><div class="metric-value" id="updated" style="font-size:18px"></div></div>
    </section>

    <section class="controls">
      <input id="search" type="search" placeholder="고민 내용 검색">
      <select id="persona"><option value="">모든 페르소나</option></select>
      <select id="emotion"><option value="">모든 감정</option></select>
      <select id="sort"><option value="newest">최신 생성순</option><option value="oldest">처음 생성순</option></select>
      <label class="auto"><input id="autoRefresh" type="checkbox" checked> 15초 자동 갱신</label>
    </section>

    <div class="results-head"><strong id="resultCount"></strong><span>카드를 클릭·선택해 텍스트를 복사할 수 있습니다.</span></div>
    <section class="grid" id="grid"></section>
    <footer id="footer"></footer>
  </main>
  <script id="dataset" type="application/json">__DATA__</script>
  <script>
    const payload = JSON.parse(document.getElementById('dataset').textContent);
    const rows = payload.rows || [];
    const $ = (id) => document.getElementById(id);
    const stateKey = 'comfortforu-generation-viewer';
    const saved = JSON.parse(localStorage.getItem(stateKey) || '{}');
    const statusNames = {running: '생성 중', completed: '생성 완료', failed: '생성 오류', paused: '생성 중지'};

    $('count').textContent = rows.length.toLocaleString('ko-KR');
    $('target').textContent = `/ ${Number(payload.target_count || 0).toLocaleString('ko-KR')}`;
    $('progress').style.width = `${Math.min(100, rows.length / Math.max(1, payload.target_count) * 100)}%`;
    $('personaCount').textContent = new Set(rows.map(r => r.persona_id).filter(Boolean)).size;
    $('emotionCount').textContent = new Set(rows.map(r => r.seed_emotion).filter(Boolean)).size;
    $('updated').textContent = new Date(payload.updated_at).toLocaleTimeString('ko-KR', {hour:'2-digit', minute:'2-digit'});
    $('modelLine').textContent = `${payload.model} · ${payload.output_file}`;
    $('statusText').textContent = statusNames[payload.status] || payload.status;
    $('status').classList.add(payload.status);
    $('footer').textContent = `문서 생성 시각 ${new Date(payload.updated_at).toLocaleString('ko-KR')}`;

    function fillSelect(id, values) {
      const select = $(id);
      [...new Set(values.filter(Boolean))].sort().forEach(value => {
        const option = document.createElement('option');
        option.value = value; option.textContent = value; select.appendChild(option);
      });
    }
    fillSelect('persona', rows.map(r => r.persona));
    fillSelect('emotion', rows.map(r => r.seed_emotion));

    ['search', 'persona', 'emotion', 'sort'].forEach(id => { if (saved[id] != null) $(id).value = saved[id]; });
    if (saved.autoRefresh != null) $('autoRefresh').checked = saved.autoRefresh;

    function situations(row) {
      try { const value = JSON.parse(row.situation_context || '[]'); return Array.isArray(value) ? value : [String(value)]; }
      catch { return [row.situation_context].filter(Boolean); }
    }
    function render() {
      const query = $('search').value.trim().toLowerCase();
      const persona = $('persona').value;
      const emotion = $('emotion').value;
      let visible = rows.filter(row =>
        (!query || String(row.worry || '').toLowerCase().includes(query)) &&
        (!persona || row.persona === persona) && (!emotion || row.seed_emotion === emotion)
      );
      if ($('sort').value === 'newest') visible = [...visible].reverse();
      $('resultCount').textContent = `${visible.length.toLocaleString('ko-KR')}개의 고민`;
      const grid = $('grid'); grid.replaceChildren();
      if (!visible.length) {
        const empty = document.createElement('div'); empty.className = 'empty';
        empty.textContent = rows.length ? '조건에 맞는 고민이 없습니다.' : '첫 번째 고민을 생성하고 있습니다…';
        grid.appendChild(empty); return;
      }
      visible.forEach((row, index) => {
        const card = document.createElement('article'); card.className = 'worry-card';
        card.style.setProperty('--accent', ['#22634b','#d67f59','#58798f','#8c6c8f'][index % 4]);
        const top = document.createElement('div'); top.className = 'card-top';
        const id = document.createElement('span'); id.textContent = row.generation_id || '';
        const personaText = document.createElement('span'); personaText.textContent = row.persona || '';
        top.append(id, personaText);
        const worry = document.createElement('div'); worry.className = 'worry'; worry.textContent = row.worry || '';
        const chips = document.createElement('div'); chips.className = 'chips';
        [row.seed_emotion, ...situations(row), row.tone?.split(':')[0]].filter(Boolean).forEach(text => {
          const chip = document.createElement('span'); chip.className = 'chip'; chip.textContent = text; chips.appendChild(chip);
        });
        card.append(top, worry, chips); grid.appendChild(card);
      });
    }
    function saveAndRender() {
      localStorage.setItem(stateKey, JSON.stringify({search:$('search').value, persona:$('persona').value, emotion:$('emotion').value, sort:$('sort').value, autoRefresh:$('autoRefresh').checked}));
      render();
    }
    ['search', 'persona', 'emotion', 'sort', 'autoRefresh'].forEach(id => $(id).addEventListener('input', saveAndRender));
    render();
    if (payload.status === 'running') setInterval(() => { if ($('autoRefresh').checked) location.reload(); }, 15000);
  </script>
</body>
</html>
"""


def render_generation_viewer(
    rows: list[dict[str, Any]],
    output: Path,
    *,
    csv_path: Path,
    target_count: int,
    model: str,
    status: str,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "rows": rows,
        "target_count": target_count,
        "model": model,
        "status": status,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "output_file": str(csv_path),
    }
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    output.write_text(HTML_TEMPLATE.replace("__DATA__", data), encoding="utf-8")
