너는 두 과거 사용자 context를 generation scaffold로 압축한다.

이 단계는 분류가 아니라 생성용 의미 추상화다. 원문에 없는 사실이나 직접 인과를 만들지 마라.
각 context에서 현재 판단에 영향을 줄 수 있는 goal/need, constraint/pressure, state만 짧게 추출하라.
두 context가 동시에 작용할 수 있는 interaction mechanism 하나를 고른다.

허용 mechanism:
RESOURCE_CONFLICT, GOAL_CONFLICT, ROLE_CONFLICT, IDENTITY_CONFLICT,
COMPETING_OBLIGATIONS, REINFORCING_PRESSURE, SHARED_ENTITY_DIFFERENT_PRESSURES,
OPPORTUNITY_VS_RISK, OTHER

CONTEXT A:
{context_a}

SOURCE SITUATION A (과거 context의 참고 label일 뿐 새 고민의 target이 아님):
{situation_a}

CONTEXT B:
{context_b}

SOURCE SITUATION B (과거 context의 참고 label일 뿐 새 고민의 target이 아님):
{situation_b}

다음 JSON만 출력하라.
{
  "latent_a": {"goal_or_need":"...", "constraint_or_pressure":"...", "state":"..."},
  "latent_b": {"goal_or_need":"...", "constraint_or_pressure":"...", "state":"..."},
  "interaction_mechanism":"RESOURCE_CONFLICT",
  "reason":"짧은 근거"
}
