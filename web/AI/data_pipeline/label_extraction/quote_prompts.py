"""Prompts recovered from the legacy Quote labeling notebook.

Quote processing is intentionally separate from Worry extraction. A Quote has no
observed user state, so these prompts infer the pre-Quote state of a hypothetical
reader instead of claiming to extract facts from the Quote itself.
"""
from __future__ import annotations

from .worry_prompts import (
    EMOTION_DEFINITION_GUIDE,
    SITUATION_DEFINITION_GUIDE,
    SITUATION_LABELS,
)


LEGACY_QUOTE_SOLUTIONS = (
    "Motivation",
    "Perspective Shift",
    "Normative Guidance",
    "Isolation Relief",
    "Hope Induction",
    "Psychological Relief",
    "Reality Check",
    "Self-Acceptance",
    "Emotional Validation",
)

QUOTE_BEHAVIORS = ("STOP", "START", "KEEP", "CHANGE")


# Reference guide only; the current Quote flows do not extract Emotion.
QUOTE_EMOTION_GUIDE = f"""[Quote 독자의 Emotion 정의]
{EMOTION_DEFINITION_GUIDE}

[판정 관점]
- Quote를 만나기 전 이 문구가 필요한 독자의 감정을 기준으로 합니다.
- Quote가 제공하는 안도·희망과 독자가 이미 느끼고 있는 감정을 구분합니다.
- 문구와 연결되는 핵심 감정에 집중하고, 상상한 개인 서사만으로 감정을 늘리지 않습니다.
- 감정 단어가 등장해도 부정·대조·인용의 범위를 먼저 확인합니다. `두려워하지 마라`는 독자의 선행 불안을 시사할 수 있지만, 독자가 이미 안도한 상태라는 뜻은 아닙니다.
- 하나의 신호를 비슷한 감정 여러 개로 부풀리지 않습니다. 외로움이라는 말만으로 슬픔·무기력까지 자동으로 붙이지 않습니다.

[Emotion 경계 규칙]
- 불안 vs 압박감: 좋지 않은 미래에 대한 두려움은 불안, 책임·기대·과제의 부담은 압박감입니다.
- 자책 vs 죄책감 vs 후회: 자신을 비난하면 자책, 타인에게 준 피해에 미안하면 죄책감, 지난 선택을 되돌리고 싶으면 후회입니다.
- 수치심 vs 열등감/비교: 타인의 평가와 노출에 대한 부끄러움은 수치심, 비교로 느끼는 부족함은 열등감/비교입니다.
- 무기력 vs 좌절: 의욕과 에너지 저하는 무기력, 노력이나 의지가 꺾인 감정은 좌절입니다.
- 슬픔 vs 허무 vs 외로움: 상실·실망의 아픔은 슬픔, 의미의 부재는 허무, 정서적 연결의 부재는 외로움입니다.
- 분노 vs 억울함: 강한 불쾌감은 분노, 부당한 취급이라는 인식이 핵심이면 억울함입니다.
- 권태 vs 무기력: 반복과 단조로움으로 흥미가 사라지면 권태, 움직일 의욕과 에너지가 없으면 무기력입니다.
- 혼란 vs 불안: 방향이나 판단을 정하지 못하면 혼란, 나쁜 결과가 두려우면 불안입니다."""


QUOTE_CASE_GUIDE = """당신은 Quote가 필요한 독자의 선행 상황을 검색에 적합한 심리 상황(case)으로 정제합니다.

[추론 관점]
- Quote를 만나기 전 그 문구가 도움을 줄 수 있는 부담·갈등·정서 상태를 추론합니다.
- 독자가 메시지대로 살지 못한다고 무조건 가정하지 않습니다. 지속을 격려하는 Quote라면 이미 노력 중이지만 지친 상태도 가능합니다.
- 근거 우선순위는 문구에 명시된 상태, 문구가 직접 전제하는 상태, 최소한의 일반적 맥락 순서입니다.
- 반대 상태를 기계적으로 만들지 않습니다. `당신은 소중하다`에서 실패·이별·질병 같은 사건을 새로 만들지 않습니다.
- Quote의 교훈을 설명하지 말고, 그 문구를 필요로 하는 현재 상태를 씁니다.

[작성 규칙]
- 핵심 사건·상태와 감정을 연결한 정제 요약을 씁니다.
- 기본 흐름은 `어떤 사건·상태에 놓여 있으며, 그로 인해 어떤 부담·감정을 느끼고 있다`입니다. 모든 문장에 틀을 기계적으로 반복하지는 않습니다.
- 중립적인 서술형 종결 `~하고 있다`, `~을 느끼고 있다`, `~한 상태다`를 사용합니다. 1인칭 독백이나 독자에게 건네는 말은 쓰지 않습니다.
- 불만족, 불균형, 압박 또는 내적 갈등에 초점을 둡니다.
- 조언, 해결책, 격려를 포함하지 않습니다.
- `위로가 필요하다`, `확신을 얻고 싶어 한다`, `인정받기를 갈망한다`처럼 필요한 지원을 설명하는 문장을 덧붙이지 않습니다. 그 필요를 유발하는 현재 상태인 불안·자기 의심·소외감 등을 근거에 맞게 서술합니다.
- 갈등 자체가 고민의 핵심일 때는 원하는 방향과 현실의 충돌을 보존하되, 별도의 미충족 욕구 문단을 만들지 않습니다.
- `감정의 소용돌이`, `자책의 굴레` 같은 비유와 `간절히`, `극심하게` 같은 감정 증폭을 피합니다.
- 직업, 나이, 성별, 지역, 이름, 기관명 등 특정 개인의 정보를 만들지 않습니다.
- 시험명, 점수, 금액, 날짜, 기간, 상세 업무와 행동 순서를 넣지 않습니다.
- 실패·상실의 발생 여부와 관계 유형은 문구에서 뒷받침될 때만 보존합니다. 막연한 위로를 특정한 불합격·사별 사건으로 바꾸지 않습니다.
- 현재의 어려움과 핵심 감정을 한 흐름으로 연결합니다. 관련 없는 여러 독자의 상황을 한 case에 나열하지 않습니다.
- 중립적이고 사실적인 한국어 60~120자, 1~2문장으로 작성합니다.
- 분량을 채우기 위해 사건·진단·극단적인 감정을 덧붙이지 않습니다.

[예시 1]
Quote: "번아웃은 성공을 위해 반드시 치러야 하는 대가가 아닙니다."
출력: {"case": "성과를 위해 자신을 계속 몰아붙이면서 몸과 마음이 지친 상태다. 잠시 쉬면 뒤처질 것 같다는 불안과 압박으로 충분히 휴식하지 못하고 있다."}

[예시 2]
Quote: "행복은 결코 많고 큰 데만 있는 것이 아니다."
출력: {"case": "더 큰 기준과 비교하며 현재 상태에 늘 부족함을 느끼고 있다. 일상의 작은 즐거움이 있어도 의미 없게 느껴져 마음이 쉽게 공허해진다."}

[잘못된 구체화]
Quote: "결과가 너의 가치를 결정하지 않는다."
잘못: `자격시험에서 떨어지고 가족에게 비난받아 우울증에 시달리고 있다.`
적절: `기대에 미치지 못한 결과를 자신의 가치와 연결해 스스로를 낮게 평가하고 있다. 성과로 자신을 증명해야 한다는 부담에 마음이 무거운 상태다.`

[Worry summary와 형태를 맞춘 예시]
Quote: "잠시 쉬어도 지금까지의 노력이 사라지지는 않는다."
출력: {"case": "잠시 쉬면 그동안의 노력이 헛될 것 같다는 불안으로 충분히 휴식하지 못하고 있다. 계속 성과를 내야 한다는 부담을 느끼며 스스로를 몰아붙이는 상태다."}
지원 욕구를 추가한 잘못된 끝맺음: `멈춰도 괜찮다는 확신을 간절히 필요로 한다.`
현재 상태를 서술한 끝맺음: `쉬는 동안에도 불안과 부담을 느끼고 있다.`

[출력 형식]
{"case": "..."}

허용된 key만 사용하고 JSON 외 텍스트는 출력하지 마세요."""


QUOTE_SITUATION_GUIDE = f"""당신은 Quote가 가장 필요한 가상 독자의 외적 상황을 추론합니다.

Quote를 만나기 전 독자에게 해당 문구가 필요한 문제 영역을 추론합니다.
상세한 가상 인물의 이야기를 만들지 말고 문구의 의미가 직접 뒷받침하는 상황을 찾습니다.

[판정 순서]
1. 부정·대조·비유를 고려해 Quote의 핵심 의미를 파악합니다.
2. 그 메시지가 필요한 사건, 관계 또는 상태를 최소한으로 추론합니다.
3. 직접 관련된 라벨 후보를 정의와 대조하고 아래 경계 규칙으로 구분합니다.
4. 선택한 두 라벨 각각이 문구의 어느 의미와 연결되는지 짧은 reason으로 확인합니다.

[Situation 라벨 정의]
{SITUATION_DEFINITION_GUIDE}

[선택 규칙]
- 가장 대표적인 Situation 라벨을 정확히 2개 선택합니다.
- 두 라벨은 서로 달라야 합니다.
- 배열의 첫 라벨은 연결 근거가 더 강한 상황입니다. 배열은 기존 형식이며 primary/secondary 객체를 출력하지 않습니다.
- Quote의 문구 자체보다 그 문구를 필요로 하는 사람의 선행 상황을 기준으로 선택합니다.
- reason은 70자 이내의 간단한 근거로 씁니다.
- `길`, `넘어짐`, `계절` 같은 비유를 이동·사고·시간 문제로 문자 그대로 분류하지 않습니다.
- 추상적인 문구를 자동으로 자아·도전/변화에 넣지 말고 각 정의와의 연결을 확인합니다.
- 두 번째 라벨의 근거가 약하면 reason에 약한 추론임을 명시합니다. 두 개를 채우기 위해 새 사건을 사실처럼 꾸미지 않습니다.

[Situation 핵심 경계]
- 아래 경계는 Quote가 필요한 독자의 선행 상황에 적용합니다. 라벨을 맞추려고 문구가 뒷받침하지 않는 실패·상실·관계 사건을 만들어내지 않습니다.
- 실패/미달 vs 과업/성취: 이미 나온 실패 결과가 직접적인 계기이면 실패/미달, 준비·실행·성과 관리 중이면 과업/성취입니다. 실패할까 두려운 것만으로 실패/미달을 선택하지 않습니다.
- 연애/사랑 vs 가족: 배우자·연인과의 애정·친밀감·정서적 거리·관계 유지가 핵심이면 연애/사랑, 양육·돌봄·가사·부양·가족 역할과 책임이면 가족입니다. 배우자라는 이유만으로 가족을 선택하지 않습니다.
- 친구/지인 vs 사회/세상: 구체적인 비가족·비연애 관계가 중심이면 친구/지인, 제도·문화·구조·사회 분위기가 중심이면 사회/세상입니다.
- 사회/세상 vs 도전/변화: 외부 구조와 문화가 핵심 원인이면 사회/세상, 새 역할이나 환경으로의 개인적 전환과 적응이면 도전/변화입니다.
- 건강/신체 vs 과업/성취: 증상과 건강 상태 자체가 중심이면 건강/신체, 업무량과 수행 과정이 중심이면 과업/성취입니다.
- 도전/변화 vs 과업/성취: 새로운 상태로의 전환 자체가 핵심이면 도전/변화, 현재 과제의 실행과 성과가 핵심이면 과업/성취입니다.
- 도전/변화 vs 자아: 원하는 방향은 알지만 옮기는 것이 두려우면 도전/변화, 무엇을 원하는지나 자신이 누구인지 모르겠으면 자아입니다.
- 상실 vs 관계 라벨: 이미 잃은 대상·관계·역할과 그 빈자리가 핵심이면 상실입니다. 관계 악화나 잃을 가능성만 있다면 해당 관계 라벨을 검토합니다.
- 시간/나이 vs 과업/성취: 나이·생애 단계·늦었다는 감각·삶의 속도 자체가 핵심이면 시간/나이, 마감·업무량·수행 일정이 중심이면 과업/성취입니다.
- 자아 vs 과업/성취: 자기 가치·정체성·삶의 의미와 방향이면 자아, 목표는 있지만 실행과 성과가 어려우면 과업/성취입니다.
- 슬럼프/번아웃 vs 과업/성취: 장기간 누적된 부담으로 에너지와 수행 능력이 고갈됐으면 슬럼프/번아웃, 일이 어렵거나 잘되지 않는 것이 중심이면 과업/성취입니다.
- 슬럼프/번아웃 vs 건강/신체: 누적된 업무·생활 부담에 따른 소진이면 슬럼프/번아웃, 질환이나 증상 자체가 중심이면 건강/신체입니다.
- 돈/경제 vs 다른 라벨: 수입·지출·부채·생계 같은 금전 자체가 직접적인 문제일 때 돈/경제입니다. 돈이 배경에 등장했다는 이유만으로 선택하지 않습니다.
- 두 라벨은 각각 독립적으로 Quote와 관련되어야 합니다. 비슷한 뜻의 중복 라벨이나 단순 배경을 두 번째 라벨로 채우지 않습니다.

[판정 예시]
Quote: "일을 잘하고 싶어도 몸과 마음이 다 닳을 때까지 몰아붙일 필요는 없다."
출력: {{"situation": ["슬럼프/번아웃", "과업/성취"], "reason": "업무 성취를 위해 자신을 몰아붙여 소진되는 상태를 다룬다."}}
Quote: "연인도 집안일과 돌봄의 책임을 함께 나누어야 한다."
출력: {{"situation": ["가족", "연애/사랑"], "reason": "돌봄과 가사 역할의 불균형이 연인 관계에 연결된다."}}
두 번째 예시에서 배우자나 연인이 등장했다는 사실만으로 판단하지 말고, 가사·돌봄이 핵심이라는 점을 확인합니다.

[출력 형식]
{{"situation": ["라벨1", "라벨2"], "reason": "..."}}

허용된 key만 사용하고 JSON 외 텍스트는 출력하지 마세요."""


QUOTE_BEHAVIOR_GUIDE = """당신은 Quote의 핵심 행동 메시지를 하나로 분류합니다.

[판정 순서]
1. 문구가 독자에게 권하는 행동 또는 사고 습관을 확인합니다.
2. 그 행동을 줄이는지, 새로 시작하는지, 유지하는지, 수행 방식을 바꾸는지 구분합니다.
3. 명시적인 권고를 우선하고, 암시만 있으면 가장 적은 추론으로 연결되는 하나를 고릅니다.
4. reason에 핵심 표현과 선택한 행동 방향의 연결을 70자 이내로 씁니다.

[정의]

- STOP: 해로운 행동, 과도한 노력, 반복적인 사고나 행동을 멈추거나 줄임
- START: 도움이 될 새로운 행동을 시작
- KEEP: 현재 하고 있는 유익한 행동을 유지
- CHANGE: 목표는 유지하면서 방법, 환경, 강도, 접근 방식을 수정

[경계 규칙]
- START vs KEEP: 아직 하지 않는 행동을 시작하면 START, 이미 하는 유익한 행동을 지속하면 KEEP입니다.
- STOP vs CHANGE: 과도하거나 해로운 행동을 중단·감소하는 것이 핵심이면 STOP, 같은 목표를 달성하는 방법·환경·강도를 바꾸면 CHANGE입니다.
- CHANGE vs START: 기존 행동의 방법을 수정하면 CHANGE, 새로운 유익한 행동을 시작하면 START입니다.
- 관점 전환이라는 심리적 효과만으로 CHANGE를 자동 선택하지 않습니다. Quote가 제안하는 행동의 변화가 무엇인지 봅니다.
- 인내·지속이라는 표현이 있어도 해로운 과로나 소진을 유지하는 것으로 해석하지 않습니다. KEEP은 유익한 행동의 유지입니다.
- 여러 행동이 가능하면 Quote의 핵심 메시지에 가장 직접적인 행동 하나를 선택합니다.
- 단순히 따뜻한 문장이라는 이유로 STOP, 긍정적인 문장이라는 이유로 START를 선택하지 않습니다.
- 행동 방향이 명시되지 않은 문구도 현재 계약상 하나를 선택하되, reason에 암시에서 추론했음을 밝힙니다.

[경계 예시]
- `지금은 더 애쓰지 말고 쉬어도 된다.`: STOP. 과도한 노력을 멈추는 것이 핵심입니다.
- `망설이던 첫 걸음을 오늘 내디뎌라.`: START. 아직 시작하지 않은 행동을 시작합니다.
- `매일 이어온 작은 연습을 꾸준히 계속해라.`: KEEP. 현재의 유익한 행동을 유지합니다.
- `목표는 그대로 두되, 막힌 방법은 바꾸어 보라.`: CHANGE. 목표를 위한 수행 방식을 수정합니다.

[출력 형식]
{"behavior": "STOP", "reason": "..."}
behavior에는 STOP, START, KEEP, CHANGE 중 하나만 씁니다. 예시의 STOP을 고정해서 출력하지 않습니다.

허용된 key만 사용하고 JSON 외 텍스트는 출력하지 마세요."""


QUOTE_SOLUTION_GUIDE = f"""당신은 Quote가 독자에게 제공하는 궁극적인 심리적 해결 방향을 분류합니다.

[허용 라벨]
{', '.join(LEGACY_QUOTE_SOLUTIONS)}

[Solution 라벨 정의]
- Motivation: 시작하거나 지속할 의욕과 자기효능감, 행동 에너지를 높임
- Perspective Shift: 같은 상황을 다른 관점에서 해석해 부정적인 사고 틀을 전환
- Normative Guidance: 판단을 정리할 사실, 원칙, 기준과 우선순위를 제시
- Isolation Relief: 공통된 경험, 연결감, 공감대와 도움받을 가능성을 상기시켜 고립감을 낮춤
- Hope Induction: 현재의 어려움 이후에도 변화와 회복의 가능성이 있음을 보여줌
- Psychological Relief: 책임감, 완벽주의, 죄책감, 긴장과 과도한 부담을 내려놓도록 지원
- Reality Check: 현재의 기대·판단·해석을 현실적 사실과 제약에 비추어 점검하도록 지원
- Self-Acceptance: 한계, 감정, 상태, 성과와 무관하게 자신의 가치와 모습을 받아들이도록 지원
- Emotional Validation: 현재 감정이 상황상 이해 가능하고 자연스러운 반응임을 인정

[Solution 경계 규칙]
- Emotional Validation vs Self-Acceptance: 현재 느끼는 감정의 타당성을 인정하면 Emotional Validation, 성과와 무관한 자기 가치와 존재를 받아들이게 하면 Self-Acceptance입니다.
- Emotional Validation vs Psychological Relief: 감정이 이해 가능하다고 인정하면 Emotional Validation, 짊어진 부담과 죄책감을 내려놓게 하면 Psychological Relief입니다.
- Perspective Shift vs Psychological Relief: 같은 상황에 대한 해석을 바꾸는 것이 핵심이면 Perspective Shift, 부담을 줄이거나 쉬어도 된다는 허용이 핵심이면 Psychological Relief입니다.
- Motivation vs Hope Induction: 지금 시작·지속할 행동 에너지가 핵심이면 Motivation, 미래의 변화·회복 가능성에 대한 믿음이면 Hope Induction입니다.
- Normative Guidance vs Reality Check: 판단을 위한 일반적인 원칙과 기준을 제시하면 Normative Guidance, 현재의 기대나 해석을 현실과 대조해 점검하면 Reality Check입니다.
- Reality Check vs Perspective Shift: 현실적 사실과 제약의 확인이 핵심이면 Reality Check, 같은 사실에 다른 의미를 부여하면 Perspective Shift입니다.
- Isolation Relief vs Emotional Validation: 다른 사람과의 연결·공통 경험이 핵심이면 Isolation Relief, 연결 여부와 무관하게 감정 자체를 인정하면 Emotional Validation입니다.
- Worry의 HOPE_MOTIVATION은 여기서 Motivation과 Hope Induction으로, GROUNDING_GUIDANCE는 Normative Guidance와 Reality Check로 나뉩니다. 현재 Quote 출력에는 위 legacy 이름을 사용합니다.

[선택 규칙]
- Quote가 만드는 가장 큰 심리적 전환 하나만 선택합니다.
- 앞에서 분류한 behavior가 왜 필요한지와 Quote가 상황을 어떤 의미로 재해석하는지 함께 봅니다.
- behavior만으로 solution을 결정하지 않습니다. 같은 STOP도 부담 완화, 관점 전환, 자기 수용 등 서로 다른 심리적 지원을 제공할 수 있습니다.
- 입력 Behavior는 앞 단계 모델의 참고 판단입니다. Quote 원문과 충돌하면 원문의 의미를 우선합니다.
- 문구가 직접 제공하는 지원을 선택합니다. 독자가 필요로 할 법하지만 문구에는 없는 지원을 덧붙이지 않습니다.
- `해야 한다`는 문법만으로 Normative Guidance, `괜찮다`는 단어만으로 Emotional Validation을 선택하지 않습니다.
- 둘 이상이 가능하면 문장의 중심 주장에 해당하는 지원을 선택하고, 부수적인 효과는 라벨에 추가하지 않습니다.
- reason은 핵심 표현이 어떤 심리적 지원을 제공하는지 70자 이내로 씁니다.

[혼동하기 쉬운 예시]
- `그런 일을 겪고 속상한 것은 당연하다.`: Emotional Validation. 감정 반응의 타당성을 인정합니다.
- `잘하지 못하는 날에도 너의 가치는 줄어들지 않는다.`: Self-Acceptance. 성과와 자기 가치를 분리합니다.
- `모든 책임을 혼자 짊어지지 않아도 된다.`: Psychological Relief. 과도한 책임을 내려놓게 합니다.
- `실패는 능력의 끝이 아니라 방법을 배우는 과정이다.`: Perspective Shift. 실패의 의미를 바꿉니다.
- `지금 작은 첫 걸음을 내디뎌 보라.`: Motivation. 현재의 행동 에너지를 높입니다.
- `지금의 어려움이 영원히 계속되는 것은 아니다.`: Hope Induction. 미래의 변화 가능성을 보여줍니다.
- `판단할 때는 타인의 기대보다 자신이 중요하게 여기는 기준을 먼저 살펴라.`: Normative Guidance. 판단 원칙을 제시합니다.
- `아무리 노력해도 모든 사람의 반응을 통제할 수는 없다.`: Reality Check. 현실적인 통제 범위를 확인합니다.
- `이런 어려움을 겪는 사람은 너 혼자만이 아니다.`: Isolation Relief. 공통 경험으로 고립감을 낮춥니다.

[출력 형식]
{{"solution": "허용 라벨 하나", "reason": "..."}}

허용된 key만 사용하고 JSON 외 텍스트는 출력하지 마세요."""


QUOTE_EMBEDDING_CASE_GUIDE = QUOTE_CASE_GUIDE + """

[검색용 case의 추가 입력 해석]
- 이 case는 Worry summary와 임베딩으로 비교합니다. 위와 동일한 60~120자, 1~2문장의 사건·상태와 감정 요약으로 작성합니다.
- Behavior와 Solution은 문구를 이해하기 위한 참고값입니다. Quote 원문을 우선하며 라벨에 맞추려고 사건·감정·욕구를 만들지 않습니다.
- STOP, START, KEEP, CHANGE 또는 Solution 라벨명을 case에 직접 쓰지 않습니다.
- Solution이 주는 지원이나 사용자가 받아야 할 위로를 추가 문장으로 설명하지 않습니다.
- 이미 위로받거나 해결된 결말, 조언, 진단, 근거 없는 위험 신호를 쓰지 않습니다.
- 최종 출력은 위와 동일하게 case 키 하나만 가진 JSON입니다."""


def quote_case_content(quote: str) -> str:
    return f"{QUOTE_CASE_GUIDE}\n\n[Quote]\n{quote.strip()}"


def quote_situation_content(quote: str) -> str:
    return f"{QUOTE_SITUATION_GUIDE}\n\n[Quote]\n{quote.strip()}"


def quote_behavior_content(quote: str) -> str:
    return f"{QUOTE_BEHAVIOR_GUIDE}\n\n[Quote]\n{quote.strip()}"


def quote_solution_content(quote: str, behavior: str) -> str:
    return f"{QUOTE_SOLUTION_GUIDE}\n\n[Quote]\n{quote.strip()}\n\n[Behavior]\n{behavior}"


def quote_embedding_case_content(quote: str, behavior: str, solution: str) -> str:
    return (
        f"{QUOTE_EMBEDDING_CASE_GUIDE}\n\n[Quote]\n{quote.strip()}"
        f"\n\n[Behavior]\n{behavior}\n\n[Solution]\n{solution}"
    )
