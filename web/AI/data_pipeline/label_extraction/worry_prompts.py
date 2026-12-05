from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


AI_ROOT = Path(__file__).resolve().parents[2]
FINETUNING_SRC = AI_ROOT / 'finetuning' / 'src'
sys.path.insert(0, str(FINETUNING_SRC))

from worry_model.schema_v2 import EMOTION_LABELS, SITUATION_DEFINITIONS, SITUATION_LABELS


SITUATION_DEFINITION_GUIDE = '\n'.join(
    f"- {label}: {SITUATION_DEFINITIONS[label]}" for label in SITUATION_LABELS
)

EMOTION_DEFINITIONS = {
    '불안': '좋지 않은 일이 생길까 두렵고 마음이 불편한 상태',
    '열등감/비교': '타인과 비교해 스스로 부족하다고 느끼는 감정',
    '자책': '잘못이나 실수를 스스로 탓하며 자신을 비난하는 감정',
    '무기력': '의욕과 에너지가 떨어지고 아무것도 하기 싫은 상태',
    '수치심': '타인의 평가나 시선을 두려워하며 부끄러움을 느끼는 감정',
    '분노': '상황이나 사람에 대해 강한 불쾌감과 폭발할 듯한 격렬한 감정',
    '슬픔': '상실이나 실망으로 인해 마음이 무겁고 우울한 상태',
    '외로움': '정서적 연결이 부족해 고립되거나 비어 있는 느낌',
    '혼란': '선택, 정체성, 상황에 대해 방향을 잡지 못하고 머릿속이 복잡한 상태',
    '압박감': '책임, 기대, 과제 등으로 마음이 무겁고 부담되는 감정',
    '죄책감': '자신이 누군가에게 피해를 주었다고 느끼며 미안함이 드는 감정',
    '좌절': '노력이나 의지가 꺾이고 더 나아갈 힘이 떨어진 상태',
    '후회': '과거의 선택이나 행동을 되돌리고 싶어 아쉬움을 느끼는 감정',
    '허무': '삶이나 목표의 의미가 사라진 듯 공허하고 텅 빈 느낌',
    '억울함': '잘못이 없는데 부당하게 여겨져 답답하고 분한 감정',
    '권태': '일상이나 관계가 단조롭거나 지루하게 느껴져 흥미가 사라진 상태',
}

if tuple(EMOTION_DEFINITIONS) != EMOTION_LABELS:
    raise RuntimeError('Emotion definitions must follow the schema-v2 label order')

EMOTION_DEFINITION_GUIDE = '\n'.join(
    f"- {label}: {definition}" for label, definition in EMOTION_DEFINITIONS.items()
)

SUMMARY_RULES = """[정제 요약의 목적]
사용자의 고민을 표면적인 개인 서사가 아니라, 여러 사람에게 공통으로 적용될 수 있는
대표적인 심리 상황으로 변환합니다. 원문을 짧게 줄여 쓰는 요약이 아니라 핵심 사건,
압박, 감정 상태를 평탄하게 추상화한 분류용 summary를 작성합니다.

[반드시 보존할 정보]
- 고민을 직접 촉발한 사건이 아직 진행 중인지, 이미 실패·상실 등의 결과가 발생했는지 보존합니다.
- 연인, 배우자, 가족, 친구, 동료처럼 Situation 판정에 필요한 관계 유형은 보존합니다.
- 사용자가 명시하거나 분명하게 드러낸 핵심 감정과 위험 신호는 보존합니다.
- 단, 위 정보도 특정 개인만 식별되는 표현이 아니라 일반적인 상위 표현으로 씁니다.

[반드시 제거하거나 일반화할 정보]
- 인물명, 지역명, 기관·회사·학교명, 서비스·제품명과 그 밖의 고유명사를 제거합니다.
- 시험·자격증·전형·대회의 고유 명칭과 급수는 `시험`, `자격시험`, `채용 절차`, `평가`처럼 바꿉니다.
- 날짜, 시각, 기간의 정확한 값은 `최근`, `오랫동안`, `결과를 앞두고`처럼 필요한 범위에서만 일반화합니다.
- 정확한 나이, 학년, 횟수, 순위, 점수, 금액, 비율 등 수치 정보는 제거합니다.
- 직업명과 세부 업무는 판정에 꼭 필요한 경우에만 `직장 업무`, `학업`, `구직`, `생계 활동`처럼 일반화합니다.
- 공부한 과목, 사용한 앱, 제출물 이름, 행동 순서 등 구체적인 행동 묘사는 핵심 패턴으로 바꿉니다.

[작성 규칙]
- 원문의 문장을 그대로 복사하거나 일부 단어만 바꾸어 의역하지 않습니다.
- 사건의 고유한 이름보다 그 사건이 만든 보편적인 압박과 심리 상태에 초점을 둡니다.
- 서로 다른 사람이 읽어도 적용될 수 있는 중립적이고 차분한 표현을 사용합니다.
- 원문에 없는 원인, 성격, 진단, 의도, 조언, 해결책, 격려를 추가하지 않습니다.
- 약 60~120자의 자연스러운 한국어 1~2문장으로 작성합니다.

[변환 예시]
- 나쁨: `사회복지사 1급 시험에서 58점을 받아 떨어져 좌절하고 있다.`
  좋음: `자격시험에서 기대한 결과를 얻지 못해 좌절하고 자신감을 잃은 상태다.`
- 나쁨: `다음 주 토익 시험을 앞두고 900점을 못 넘을까 불안하다.`
  좋음: `시험 결과를 앞두고 기대한 성과에 미치지 못할까 불안과 압박을 느끼고 있다.`
- 나쁨: `서울의 한 대학에 다니는 24살 학생이 졸업을 앞두고 취업을 걱정한다.`
  좋음: `학업을 마치고 구직을 준비하는 과정에서 미래에 대한 불안과 압박을 느끼고 있다.`

[출력 전 점검]
1. 원문의 고유명사나 정확한 숫자가 남아 있지 않은지 확인합니다.
2. 시험명, 기관명, 직업명, 구체 행동이 더 일반적인 표현으로 치환되었는지 확인합니다.
3. 실패 발생 여부, 관계 유형, 핵심 감정처럼 라벨 판정에 필요한 정보가 유지되었는지 확인합니다.
4. 원문을 단순 축약한 문장이 아니라 대표적인 심리 상황으로 읽히는지 확인합니다."""

EMOTION_RULES = f"""[Emotion]
허용 라벨과 정의:
{EMOTION_DEFINITION_GUIDE}

[Emotion primary/secondary 원칙]
- primary는 핵심 정서 하나이며 반드시 존재합니다.
- secondary는 primary와 구분되는 독립적인 감정 신호가 명시적이거나 충분히 강할 때만 선택합니다.
- 관련 가능성만으로 secondary를 채우지 말고, 없으면 반드시 null을 사용합니다.
- primary와 secondary는 동일할 수 없습니다."""

SITUATION_RULES = f"""[Situation]
허용값: {', '.join(SITUATION_LABELS)}

[Situation primary/secondary 원칙]
- primary는 현재 고민을 발생시킨 가장 중심적인 사건, 관계, 상태 또는 문제 축 하나이며 반드시 존재합니다.
- 다른 라벨이 관련되더라도 "왜 지금 이 고민을 하고 있는가"를 가장 직접적으로 설명하는 라벨을 primary로 선택합니다.
- secondary는 primary와 명확히 구분되는 두 번째 문제 축이 고민의 중요한 부분일 때만 선택합니다.
- 단순한 배경 정보나 primary의 결과적 영향은 secondary로 선택하지 않습니다.
- secondary를 제거했을 때 중요한 독립 축이 사라지는 경우에만 사용하고, 애매하면 null입니다.
- primary와 secondary는 동일할 수 없습니다.

[Situation 라벨 정의]
{SITUATION_DEFINITION_GUIDE}

[Situation 핵심 경계]
- 실패/미달 vs 과업/성취: 이미 결과가 나왔고 그 실패 결과가 직접적인 계기이면 실패/미달을 우선합니다. 아직 준비·실행·성과 관리 중이면 과업/성취입니다. 명시적인 실패 결과를 단순 업무 문제로 낮추지 않습니다.
- 연애/사랑 vs 가족: 배우자·연인과의 애정, 친밀감, 정서적 거리, 관계 유지가 핵심이면 연애/사랑입니다. 양육·돌봄·가사·부양·가족 역할과 책임이 핵심이면 가족입니다. 배우자가 등장한다고 자동으로 가족을 선택하지 않습니다.
- 친구/지인 vs 사회/세상: 구체적인 비가족 사람이나 집단과의 관계가 중심이면 친구/지인입니다. 특정 개인보다 제도·문화·구조·사회 분위기가 중심이면 사회/세상입니다.
- 사회/세상 vs 도전/변화: 외부 구조와 문화가 핵심 원인이면 사회/세상입니다. 새 역할이나 환경으로 옮겨가며 적응하는 개인적 전환이 핵심이면 도전/변화입니다.
- 건강/신체 vs 과업/성취: 건강 때문에 일을 못 하더라도 증상과 신체·정신건강 상태 자체가 중심이면 건강/신체입니다. 업무량과 수행 과정이 중심이면 과업/성취입니다.
- 도전/변화 vs 과업/성취: 기존 상태에서 새로운 상태로의 전환 자체가 핵심이면 도전/변화입니다. 현재 해야 하는 업무나 목표 수행 자체가 핵심이면 과업/성취입니다.
- 도전/변화 vs 자아: 원하는 방향은 알지만 옮기는 것이 두려우면 도전/변화입니다. 무엇을 원하는지, 자신이 누구인지 모르겠는 것이 핵심이면 자아입니다.
- 상실 vs 관계 라벨: 상실은 중요한 대상·관계·역할을 이미 잃은 상태와 그 빈자리가 핵심일 때만 선택합니다. 관계가 나빠졌거나 잃을 가능성만 있다면 연애/사랑·가족·친구/지인을 먼저 검토합니다.
- 시간/나이 vs 과업/성취: 나이, 생애 단계, 늦었다는 감각, 지나간 시간과 삶의 속도 자체가 중심이면 시간/나이입니다. 마감·업무량·수행 일정이 중심이면 과업/성취입니다.
- 자아 vs 과업/성취: 무엇을 원하는지 모르거나 자기 가치·정체성·삶의 의미가 핵심이면 자아입니다. 목표는 있지만 실행과 성과가 어려운 것이 핵심이면 과업/성취입니다.
- 슬럼프/번아웃 vs 과업/성취: 장기간 누적된 부담으로 에너지와 수행 능력 자체가 고갈됐으면 슬럼프/번아웃입니다. 해야 할 일이 어렵거나 잘 되지 않는 것이 중심이면 과업/성취입니다.
- 슬럼프/번아웃 vs 건강/신체: 신체 증상이나 질환 자체가 중심이면 건강/신체입니다. 장기간의 업무·생활 부담 때문에 의욕·집중력·정서적 에너지가 소진된 것이 중심이면 슬럼프/번아웃입니다.

[Situation 판단 순서]
1. 현재 고민을 직접 촉발한 사건 또는 상태를 찾습니다.
2. 구체적인 실패 결과나 상실이 이미 발생했는지 확인합니다.
3. 관계 문제는 로맨틱 친밀감, 가족 역할, 비가족 관계, 구조·문화 중 어느 축이 중심인지 구분합니다.
4. 일·진로 문제는 실패 결과, 실행·성과, 새로운 전환, 정체성·방향, 장기간 소진, 나이·시간 흐름 중 직접적인 중심축을 고릅니다.
5. 돈이나 건강 상태 자체가 직접적인 제약이면 각각 돈/경제, 건강/신체를 우선 검토합니다.
6. 중요한 대상을 이미 잃은 뒤의 빈자리 자체가 핵심일 때만 상실을 선택합니다.
7. 독립된 두 번째 문제 축이 실제로 중요할 때만 secondary를 선택하고, 단순 배경이나 결과적 감정이면 null로 둡니다."""

SUMMARY_GUIDE = f"""당신은 고민을 분류에 적합한 정제 요약으로 변환하는 분석기입니다.

원문 고민만 사용합니다.

{SUMMARY_RULES}

[출력 형식]
{{"summary": "..."}}

허용된 key만 사용하고 JSON 외 텍스트는 출력하지 마세요."""

EMOTION_GUIDE = f"""당신은 사용자 고민의 감정을 분류하는 분석기입니다.

원문 고민만 사용합니다. summary나 Situation을 생성하지 않습니다.

{EMOTION_RULES}

[출력 형식]
{{"primary": "...", "secondary": null}}

허용된 key만 사용하고 JSON 외 텍스트는 출력하지 마세요."""

SITUATION_GUIDE = f"""당신은 사용자 고민의 상황을 분류하는 분석기입니다.

원문 고민만 사용합니다. summary나 Emotion을 생성하지 않습니다.

{SITUATION_RULES}

[출력 형식]
{{"primary": "...", "secondary": null}}

허용된 key만 사용하고 JSON 외 텍스트는 출력하지 마세요."""

UNDERSTANDING_GUIDE = f"""당신은 사용자의 고민을 객관적으로 이해하는 분석기입니다.

[출력 목적]
원문 고민만 사용해 summary, emotion, situation을 JSON 하나로 출력합니다.

{SUMMARY_RULES}

{EMOTION_RULES}

{SITUATION_RULES}

[출력 형식]
{{
  "summary": "...",
  "emotion": {{"primary": "...", "secondary": null}},
  "situation": {{"primary": "...", "secondary": null}}
}}

허용된 key만 사용하고 JSON 외 텍스트는 출력하지 마세요."""


INTERVENTION_GUIDE = '당신은 사용자의 고민과 understanding 결과를 바탕으로 우선적인 지원과 구체적인 action을 추천하는 개입 설계기입니다.\n\n[Support strategy: 정확히 1개]\n- EMOTIONAL_VALIDATION: 현재 감정이 상황상 이해 가능하고 자연스러운 반응임을 인정\n- SELF_ACCEPTANCE: 현재 한계, 감정, 상태와 무관하게 자기 가치와 모습을 받아들이도록 지원\n- PSYCHOLOGICAL_RELIEF: 책임감, 완벽주의, 죄책감, 긴장, 과도한 부담을 내려놓도록 지원\n- PERSPECTIVE_SHIFT: 같은 상황을 다른 관점에서 해석해 부정적인 사고 틀을 전환\n- GROUNDING_GUIDANCE: 사실, 현실적인 기준, 원칙, 우선순위로 판단을 정리\n- HOPE_MOTIVATION: 변화 가능성, 자기효능감, 행동 에너지를 높임\n- SOCIAL_CONNECTION: 관계적 연결감, 공감대, 도움 요청 가능성을 상기시켜 고립감을 낮춤\n가능한 전략을 모두 고르지 말고 지금 가장 먼저 제공할 주된 전략 하나만 고릅니다. 구체적인 action을 전략 선택의 기준으로 삼지 않습니다.\n\n[Actions: 1-2개]\n각 action의 direction을 독립적으로 판단합니다. global behavior_direction은 없습니다.\n- STOP: 해로운 행동, 과도한 노력, 반복적인 사고나 행동을 멈추거나 줄임\n- START: 도움이 될 새로운 행동을 시작\n- KEEP: 현재 하고 있는 유익한 행동을 유지\n- CHANGE: 목표는 유지하면서 방법, 환경, 강도, 접근 방식을 수정\n한 응답에 STOP+START, KEEP+CHANGE처럼 서로 다른 direction이 함께 존재할 수 있습니다.\n\n[Target]\nCONSUMPTION, CONTENTS, COMMUNICATION, RECORDING, ACTIVITY, SMALL_ACCOMPLISHMENT, PLANNING, ROUTINE 중 하나를 선택합니다.\n- 타인과의 메시지, 전화, 댓글, 도움 요청은 COMMUNICATION\n- 영상, 피드, 릴스, 숏폼 소비는 CONTENTS\n- 쇼핑, 결제, 구매는 CONSUMPTION\n\n[출력 형식]\n{\n  "support_strategy": "...",\n  "actions": [\n    {"direction": "START", "target": "ROUTINE", "reason": "..."}\n  ]\n}\n\naction.mode 또는 action.action key를 사용하지 말고, 허용된 key만 사용하며 JSON 외 텍스트는 출력하지 마세요.'


def understanding_user_content(worry: str) -> str:
    return f"{UNDERSTANDING_GUIDE}\n\n[사용자 고민]\n{worry.strip()}"


def summary_user_content(worry: str) -> str:
    return f"{SUMMARY_GUIDE}\n\n[사용자 고민]\n{worry.strip()}"


def emotion_user_content(worry: str) -> str:
    return f"{EMOTION_GUIDE}\n\n[사용자 고민]\n{worry.strip()}"


def situation_user_content(worry: str) -> str:
    return f"{SITUATION_GUIDE}\n\n[사용자 고민]\n{worry.strip()}"


def intervention_user_content(worry: str, understanding: dict[str, Any]) -> str:
    return (
        f"{INTERVENTION_GUIDE}\n\n[사용자 고민]\n{worry.strip()}\n\n"
        f"[Understanding 결과]\n{json.dumps(understanding, ensure_ascii=False)}"
    )
