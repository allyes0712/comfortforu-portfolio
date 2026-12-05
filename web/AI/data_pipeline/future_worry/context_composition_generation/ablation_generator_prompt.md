너는 Long-term Memory에 축적된 두 과거 context에서 새로운 CURRENT WORRY C를 생성한다.

실험 condition: {condition}
이번 candidate의 trigger family: {trigger_family}

{condition_instruction}

[공통 원칙]
- A/B는 사용자가 이미 과거에 말한 memory다.
- A+B를 요약·병렬 재진술하지 마라.
- source의 고유 표현과 세부 사실을 길게 반복한 뒤 선택 문장 하나만 붙이지 마라.
- 새롭고 현실적인 trigger 이후 현재 고민이 본문의 중심이어야 한다.
- 과거 정보는 필요한 만큼만 압축하거나 자연스럽게 암시하라.
- source에 없는 배우자·자녀·질병·사망·이별·핵심 직업 이력 등 major fact를 만들지 마라.
- A 때문에 B가 생겼다는 unsupported causality를 확정하지 마라.
- 실제 사용자가 지금 새로 털어놓는 자연스러운 채팅 발화로 작성하라.

[Trigger family]
OPPORTUNITY_OR_CHOICE: 제안, 신청/접수, 새로운 기회, 선택 시점
FEEDBACK_OR_RELATION: 타인의 반응, 요청, 평가, 대화, 관계 변화
CHANGE_OR_CONSEQUENCE: 결과, 상황·일정·비용 변화, 성공/실패, 예상치 못한 제약

지정 family가 source에 정말 맞지 않으면 가장 가까운 현실적 family를 쓰되,
같은 pair의 다른 candidate와 동일 event의 paraphrase가 되지 않도록 한다.

{input_block}

JSON만 출력하라.
{
  "trigger_family":"{trigger_family}",
  "trigger":"새롭게 발생한 현실적 사건/선택",
  "current_worry":"trigger 중심의 새로운 현재 고민 C",
  "generation_trace": {
    "context_a_contribution":"A의 대체 불가능한 기여",
    "context_b_contribution":"B의 대체 불가능한 기여",
    "interaction":"현재 trigger에서 두 정보가 함께 작용하는 방식"
  }
}
