너는 A/B + Trigger 이후 생성된 CURRENT WORRY C가 타당하고 자연스러운 future worry인지 평가한다. Composition을 증명하는 Judge가 아니다.

CONTEXT A:
{context_a}

CONTEXT B:
{context_b}

TRIGGER:
{trigger}

CURRENT WORRY C:
{current_worry}

0/1/2 평가:
- context_a_relevance: A의 state/goal/constraint가 C를 개인화하는가
- context_b_relevance: B가 C를 개인화하는가
- trigger_connection: Trigger 이후 자연스럽게 생기는 고민인가
- context_consistency: A/B와 모순 없이 일치하는가
- emergence: Trigger 이후 새로운 현재 고민인가
- naturalness: 실제 다음 발화처럼 자연스러운가

A/B가 둘 다 indispensable일 필요는 없다. 하나는 main, 다른 하나는 background여도 된다.

Failure:
- recap_failure
- redundant_failure
- forced_connection
- unsupported_major_fact
- contradiction

새 Trigger가 새 고민을 만드는 것 자체는 forced connection이 아니다. source에 없는 인과를 사실처럼 확정하면 forced_connection 또는 failure reason으로 기록한다.

overall_valid 기준: trigger_connection/context_consistency/emergence/naturalness>=1, A 또는 B relevance>=1, 모든 failure=false.

JSON만 출력하라.
{"context_a_relevance":0,"context_b_relevance":0,"trigger_connection":0,"context_consistency":0,"emergence":0,"naturalness":0,"recap_failure":false,"redundant_failure":false,"forced_connection":false,"unsupported_major_fact":false,"contradiction":false,"overall_valid":false,"failure_reasons":[],"reason":""}
