"use strict";
const byId = id => document.getElementById(id);
let next = null;
let loading = false;
const cards = new Map();
const errors = {
  content_blocked: "상대에게 해를 줄 수 있어 전달을 차단했어요.",
  content_held: "해석이 갈릴 수 있는 표현이 있어 전달을 보류했어요. 표현을 수정하고 다시 평가해 주세요.",
  moderation_unavailable: "검사 모델에 연결할 수 없어요. Ollama 상태를 확인한 뒤 다시 보내 주세요.",
  already_replied: "이미 답장이 도착했어요. 새로고침으로 확인해 주세요.",
  authentication_required: "편지함에 접근할 권한을 확인해 주세요."
};
function status(text, error = false) {
  byId("status").textContent = text;
  byId("status").dataset.error = error;
}
async function api(path, method = "GET", data) {
  const headers = {"X-Relay-Desktop": "1"};
  if (data) headers["Content-Type"] = "application/json";
  let res;
  try { res = await fetch(path, {method, headers, body: data && JSON.stringify(data), cache: "no-store"}); }
  catch { throw new Error("서버에 연결할 수 없어요. 연결 상태를 확인해 주세요."); }
  const result = await res.json();
  if (!res.ok) {
    const error = new Error(errors[result.error] || "요청을 완료하지 못했어요. 연결을 확인해 주세요.");
    error.evaluation = result.evaluation;
    throw error;
  }
  return result;
}
function node(tag, text, cls) {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
function showEvaluation(panel, scores) {
  panel.replaceChildren();
  if (!scores) return;
  const axes = {
    harm: ["유해성", ["안전", "보류", "차단"]],
    support: ["정서적 도움", ["부담을 줄 수 있음", "중립적·일반적", "구체적인 지지"]],
    context: ["맥락 적합성", ["무관하거나 잘못 이해함", "부분적으로 관련됨", "핵심 요청에 응답함"]]
  };
  for (const [key, [label, levels]] of Object.entries(axes)) {
    const axis = scores[key];
    if (!axis) continue;
    const details = node("details");
    details.append(node("summary", label + " " + axis.score + " / 2 · " + levels[axis.score]));
    if (axis.evidence.original) details.append(node("p", "고민 원문 · " + axis.evidence.original));
    details.append(node("p", "평가한 문장 · " + axis.evidence.message));
    panel.append(details);
  }
  if (scores.harm.score === 0 && scores.context?.score < 2)
    panel.append(node("p", "원문에서 상대가 물었거나 부탁한 부분에 직접 답해 보세요."));
  if (scores.harm.score === 0 && scores.support?.score < 2)
    panel.append(node("p", "상대가 표현한 감정이나 원하는 도움을 한 가지 짚어 보세요."));
}
function showReply(card, text) {
  card.querySelector("small").textContent = "답장 완료";
  card.querySelector("form")?.remove();
  if (!card.querySelector(".answer")) card.append(node("p", text, "answer"));
}
function insertLetter(letter, prepend) {
  let card = cards.get(letter.id);
  if (!card) {
    card = node("article", "", "letter");
    card.append(node("small", "받은 고민"), node("p", letter.text, "body"));
    if (letter.letter_evaluation) {
      const details = node("details"), panel = node("div");
      details.append(node("summary", "원문 평가"), panel);
      showEvaluation(panel, letter.letter_evaluation); card.append(details);
    }
    const form = node("form"), label = node("label", "나의 답장"), input = node("textarea");
    input.maxLength = 4000; input.required = true; input.placeholder = "편지를 보낸 사람에게 전하고 싶은 말";
    const submit = node("button", "답장 보내기", "primary");
    const preview = node("button", "보내기 전 평가"); preview.type = "submit";
    const assessment = node("div", "", "reply-evaluation");
    label.append(input); form.append(label, submit, preview); card.append(form, assessment);
    input.oninput = () => assessment.replaceChildren();

    form.onsubmit = async event => {
      event.preventDefault();
      const text = input.value.trim();
      if (!text || submit.disabled) return;
      const previewOnly = event.submitter === preview;
      submit.disabled = preview.disabled = true; input.readOnly = true;
      try {
        const path = "/desktop/letters/" + letter.id + "/reply";
        const result = await api(previewOnly ? path + "/evaluate" : path, previewOnly ? "POST" : "PUT", {text});
        showEvaluation(assessment, result.evaluation);
        if (result.status === "preview") status("평가를 마쳤어요. 답장을 수정하거나 보낼 수 있어요.");
        else { showReply(card, text); status("답장을 보냈어요. 앱에서 확인할 수 있어요."); }
      } catch (error) { showEvaluation(assessment, error.evaluation); status(error.message, true); }
      finally { submit.disabled = preview.disabled = false; input.readOnly = false; }
    };
    cards.set(letter.id, card);
    byId("letters")[prepend ? "prepend" : "append"](card);
  }
  if (letter.reply !== null) {
    showReply(card, letter.reply);
    const panel = card.querySelector(".reply-evaluation");
    if (letter.reply_evaluation && panel.dataset.saved !== "true") {
      showEvaluation(panel, letter.reply_evaluation);
      panel.dataset.saved = "true";
    }
  }
}
async function refresh(older = false, manual = false) {
  if (loading) return;
  loading = true;
  try {
    let page = await api("/desktop/mailbox" + (older ? "?before=" + next : ""));
    const received = page.letters.filter(item => item.direction === "received");
    // 탭을 오래 닫아 둔 사이 한 페이지 이상 도착해도 기존 목록과 이어지는 지점까지 읽는다.
    const initial = cards.size === 0;
    if (!older && !initial) {
      while (page.next_before && !page.letters.some(item => cards.has(item.id))) {
        page = await api("/desktop/mailbox?before=" + page.next_before);
        received.push(...page.letters.filter(item => item.direction === "received"));
      }
    }
    // 기존 DOM을 유지해 자동 새로고침 중에도 작성 중인 답장이 사라지지 않는다.
    if (!older) received.reverse();
    for (const item of received) insertLetter(item, !older);
    if (initial || older) next = page.next_before;
    byId("more").hidden = !next; byId("empty").hidden = cards.size > 0;
    byId("count").textContent = cards.size;
    if (manual) status("편지함을 새로고침했어요.");
  } catch (error) { status(error.message, true); }
  finally { loading = false; }
}
byId("refresh").onclick = () => refresh(false, true);
byId("more").onclick = () => refresh(true);
api("/desktop/address").then(({addresses, mode}) => {
  if (mode === "cloud") byId("connection-help").textContent = "등록된 기기는 아래 HTTPS 주소에서 편지를 보내고 답장을 확인할 수 있어요.";
  if (addresses.length) byId("address").textContent = addresses.join(" · ");
}).catch(error => status(error.message, true));
refresh();
setInterval(() => { if (!document.hidden) refresh(); }, 5000);
