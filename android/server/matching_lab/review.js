const el = id => document.getElementById(id);
const outcomes = {correct: "올바른 연결", wrong: "오연결", missed: "미연결 · 기대 후보 있음", withheld: "미연결 · 적합 후보 없음"};
const splits = {calibration: "기준 선정용", holdout: "최종 검증용"};

function make(tag, text, className) {
  const item = document.createElement(tag);
  item.textContent = text;
  if (className) item.className = className;
  return item;
}

function outcome(row) {
  if (row.selected === null) return row.expected === null ? "withheld" : "missed";
  return row.selected === row.expected ? "correct" : "wrong";
}

function showLetter(row, profiles, recipientLabel) {
  const state = outcome(row);
  const scores = Object.entries(row.scores).sort((a, b) => b[1] - a[1]);
  const [first, high] = scores[0];
  const box = document.createElement("details");
  const summary = document.createElement("summary");
  const meta = make("span", row.id + " · " + splits[row.split] + " · " + row.kind, "case-meta");
  const badge = make("span", outcomes[state], "case-state " + state);
  summary.append(meta, badge, make("span", row.text, "case-text"),
    make("span", "기대 수신자 " + (row.expected ?? "없음") + "　·　" + recipientLabel + " " + (row.selected ?? "없음") +
      "　·　1위 " + first + " (" + high.toFixed(4) + ")", "case-meta"));
  box.append(summary);
  // 기기에서 측정한 순위와 고민의 위치를 사용한다. 반올림한 화면 점수로 판정을 다시 계산하지 않는다.
  box.addEventListener("toggle", () => {
    if (!box.open || box.querySelector("ol")) return;
    const list = document.createElement("ol");
    for (const [owner, score] of scores) {
      const labels = [];
      if (owner === row.expected) labels.push("기대 수신자");
      if (owner === row.selected) labels.push(recipientLabel);
      const index = row.best_index[owner];
      const item = document.createElement("li");
      item.append(make("strong", "후보 " + owner + " · " + score.toFixed(4)),
        make("span", labels.length ? "　" + labels.join(" · ") : "", "case-meta"),
        make("span", "고민 " + (index + 1) + " · " + profiles[owner][index], "evidence"));
      list.append(item);
    }
    box.append(make("h3", "후보별 순위와 가장 비슷한 고민"), list);
  });
  return box;
}

async function startReview() {
  const response = await fetch("/review/data");
  if (!response.ok) throw new Error();
  const {threshold, profiles, letters} = await response.json();
  el("intro").textContent = "합성 편지 " + letters.length + "통 · 수신 후보 " + Object.keys(profiles).length +
    "명 · 평가 당시 연결 기준 " + threshold.toFixed(2);
  for (const [owner, history] of Object.entries(profiles)) {
    const section = document.createElement("section");
    const list = document.createElement("ol");
    list.append(...history.map(text => make("li", text)));
    section.append(make("h3", "후보 " + owner), list);
    el("profiles").append(section);
  }
  const picker = el("outcome");
  const cutoff = el("threshold");
  const params = new URLSearchParams(location.search);
  // 저장된 점수로 요청한 0.60·0.65와 평가 당시 기준의 연결 결과를 비교한다.
  for (const value of new Set([threshold, 0.60, 0.65])) {
    cutoff.add(new Option(value.toFixed(2) + (value === threshold ? " (평가 기준)" : " (비교)"), value.toFixed(2)));
  }
  if ([...cutoff.options].some(opt => opt.value === params.get("threshold"))) cutoff.value = params.get("threshold");
  let reviewed = [];

  function applyThreshold(wantedOutcome) {
    const value = Number(cutoff.value);
    // 원본 판정은 보존하고, 비교할 때만 서버와 같은 최고 점수·경계 포함 규칙을 원래 정밀도로 적용한다.
    reviewed = letters.map(row => {
      const top = Object.entries(row.scores).reduce((best, cur) => cur[1] > best[1] ? cur : best);
      const selected = value === threshold ? row.selected : (top[1] >= value ? top[0] : null);
      return {...row, selected, changed: selected !== row.selected};
    });
    picker.replaceChildren(new Option("전체 판정", ""));
    for (const [key, label] of Object.entries(outcomes)) {
      picker.add(new Option(label + " (" + reviewed.filter(r => outcome(r) === key).length + ")", key));
    }
    if (value !== threshold) {
      picker.add(new Option(threshold.toFixed(2) + " 대비 변경 (" + reviewed.filter(r => r.changed).length + ")", "changed"));
    }
    if ([...picker.options].some(opt => opt.value === wantedOutcome)) picker.value = wantedOutcome;
    filter();
  }

  function filter() {
    const query = el("search").value.trim().toLowerCase();
    const rows = reviewed.filter(r => (!picker.value || outcome(r) === picker.value || (picker.value === "changed" && r.changed))
      && (!el("split").value || r.split === el("split").value)
      && (r.id.toLowerCase().includes(query) || r.text.toLowerCase().includes(query)));
    const label = Number(cutoff.value) === threshold ? "실제 수신자" : "예상 수신자";
    el("letters").replaceChildren(...rows.map(r => showLetter(r, profiles, label)));
    el("count").textContent = rows.length ? rows.length + "통 · 편지를 펼치면 후보별 점수와 원문을 볼 수 있습니다."
      : "조건에 맞는 편지가 없습니다.";
  }
  picker.addEventListener("change", filter);
  cutoff.addEventListener("change", () => applyThreshold(picker.value));
  el("split").addEventListener("change", filter);
  el("search").addEventListener("input", filter);
  applyThreshold(params.get("outcome"));
  el("workspace").hidden = false;
}

startReview().catch(() => {
  el("intro").textContent = "평가 데이터를 불러오지 못했습니다. 로컬 서버를 확인하고 새로고침해 주세요.";
});
