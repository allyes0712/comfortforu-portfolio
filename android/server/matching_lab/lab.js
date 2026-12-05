const byId = id => document.getElementById(id);
const users = byId("users");
const statusLine = byId("status");
const editor = byId("editor");
let settings;
let nextNumber = 1;

function node(tag, text, className) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

function clearResults() {
  byId("output").hidden = true;
  statusLine.textContent = "";
  for (const input of users.querySelectorAll("input, textarea")) input.setCustomValidity("");
}

function syncControls() {
  byId("add").disabled = users.childElementCount >= settings.userLimit;
  for (const button of users.querySelectorAll(".remove")) button.disabled = users.childElementCount <= 2;
}

function addUser(name, worries = "", letter = "") {
  const card = byId("card").content.firstElementChild.cloneNode(true);
  card.querySelector("input").value = name || ("사용자 " + nextNumber);
  nextNumber++;
  card.querySelector('[name="worries"]').value = worries;
  card.querySelector('[name="letter"]').value = letter;
  card.querySelector(".remove").addEventListener("click", () => {
    card.remove();
    clearResults();
    syncControls();
  });
  users.append(card);
  clearResults();
  syncControls();
  return card;
}

function readUsers() {
  const names = new Set();
  return Array.from(users.children, card => {
    const nameInput = card.querySelector("input");
    const history = card.querySelector('[name="worries"]');
    const name = nameInput.value.trim();
    const worries = history.value.split(/\r?\n/).map(t => t.trim()).filter(Boolean);
    if (!name || names.has(name)) nameInput.setCustomValidity("서로 구분되는 이름을 입력하세요.");
    if (!worries.length) history.setCustomValidity("고민을 한 줄 이상 입력하세요.");
    names.add(name);
    return {name, worries, letter: card.querySelector('[name="letter"]').value.trim()};
  });
}

function render(results) {
  const cards = byId("results");
  cards.replaceChildren();
  for (const result of results) {
    const details = document.createElement("details");
    details.open = cards.childElementCount === 0;
    const heading = document.createElement("summary");
    const top = result.candidates[0];
    heading.append(node("span", result.sender + " → " + (result.recipient || "미연결"),
                        result.recipient ? "decision" : "miss"),
                   node("span", "최고 " + top.score.toFixed(4), "score"));
    details.append(heading, node("p", "보낸 고민 · " + result.letter, "query"));
    const list = document.createElement("ol");
    list.setAttribute("aria-label", "후보별 순위와 가장 가까운 고민");
    for (const candidate of result.candidates) {
      const item = document.createElement("li");
      // 사용자 입력은 텍스트 노드로 표시하고, 실제 선택 판정은 서버 응답을 그대로 쓴다.
      item.append(node("strong", candidate.name), node("span", candidate.score.toFixed(4), "score"),
                  node("span", candidate.worry, "evidence"));
      list.append(item);
    }
    details.append(list);
    cards.append(details);
  }
  const connected = results.filter(row => row.recipient !== null).length;
  byId("summary").textContent = "연결 " + connected + "통 · 미연결 " + (results.length - connected) +
    "통. 각 결과를 펼치면 후보별 점수와 가장 비슷한 고민을 볼 수 있어요.";
  byId("output").hidden = false;
}

const errors = {
  embedding_model_missing: "PC의 Ollama에 임베딩 모델이 없습니다. 실행 안내의 ollama create 명령으로 등록하세요.",
  embedding_unavailable: "임베딩을 계산하지 못했습니다. PC의 Ollama 실행 상태를 확인하고 다시 시도하세요.",
  text_too_long: "모델의 입력 길이를 넘었습니다. 긴 고민이나 편지를 짧게 줄여 주세요.",
  user_name: "각 사용자의 이름을 서로 다르게 입력하세요.",
  worries_required: "각 사용자의 고민을 한 줄 이상 입력하세요.",
  invalid_body_size: "입력이 너무 큽니다. 오래된 고민이나 긴 문장을 줄여 주세요."
};
byId("lab").addEventListener("submit", async event => {
  event.preventDefault();
  const payload = readUsers();
  if (!event.target.reportValidity()) return;
  clearResults();
  editor.disabled = true;
  statusLine.textContent = "고민을 벡터로 변환하고 사용자별 수신자를 찾고 있어요…";
  try {
    const response = await fetch("/match", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({users: payload})});
    const body = await response.json();
    if (!response.ok) throw new Error(errors[body.error] || "매칭에 실패했습니다. 입력을 확인하고 다시 시도하세요.");
    render(body.results);
    statusLine.textContent = "";
    byId("output").scrollIntoView({block: "nearest"});
  } catch (e) {
    statusLine.textContent = e.message;
  } finally {
    editor.disabled = false;
  }
});
users.addEventListener("input", clearResults);
byId("add").addEventListener("click", () => addUser().querySelector("input").select());

async function start() {
  const response = await fetch("/settings");
  if (!response.ok) throw new Error();
  settings = await response.json();
  byId("guide").textContent = "오래된 순서로 한 줄에 한 건씩 입력하세요. 최근 " + settings.profileLimit +
    "건을 각각 비교해 본인을 제외한 최고 점수가 " + settings.threshold + " 이상이면 한 명에게 연결합니다.";
  // 예시는 처음부터 연결과 미연결을 비교할 수 있게 하며, 모든 입력은 바로 편집 가능하다.
  addUser("하린", "다음 주 채용 면접을 앞두고 답변을 잊을까 봐 긴장돼요.");
  addUser("도윤", "이직을 준비하고 있어요.\n채용 면접을 앞두고 답변을 잊을까 봐 긴장돼요.");
  addUser("서우", "반려견의 건강검진 결과가 나올 때까지 마음이 불안해요.");
  editor.disabled = false;
}
start().catch(() => {statusLine.textContent = "실험 설정을 불러올 수 없습니다. 로컬 서버를 확인한 뒤 새로고침해 주세요.";});
