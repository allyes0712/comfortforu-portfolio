from __future__ import annotations

import json
import re
from enum import Enum
from typing import Any


class Emotion(str, Enum):
    ANXIETY = "불안"
    INFERIORITY_COMPARISON = "열등감/비교"
    SELF_BLAME = "자책"
    HELPLESSNESS = "무기력"
    SHAME = "수치심"
    ANGER = "분노"
    SADNESS = "슬픔"
    LONELINESS = "외로움"
    CONFUSION = "혼란"
    PRESSURE = "압박감"
    GUILT = "죄책감"
    FRUSTRATION = "좌절"
    REGRET = "후회"
    EMPTINESS = "허무"
    INJUSTICE = "억울함"
    BOREDOM = "권태"


class Situation(str, Enum):
    """The fixed schema v2 situation taxonomy.

    A situation primary names the event, relationship, state, or problem axis that
    most directly explains why the user is raising the worry now. A secondary is
    reserved for a distinct second axis, not background context or a downstream
    effect.
    """

    FAILURE_SHORTFALL = "실패/미달"
    ROMANCE_LOVE = "연애/사랑"
    FAMILY = "가족"
    FRIENDS_ACQUAINTANCES = "친구/지인"
    SOCIETY_WORLD = "사회/세상"
    MONEY_ECONOMY = "돈/경제"
    HEALTH_BODY = "건강/신체"
    CHALLENGE_CHANGE = "도전/변화"
    LOSS = "상실"
    TIME_AGE = "시간/나이"
    SELF_IDENTITY = "자아"
    TASK_ACHIEVEMENT = "과업/성취"
    SLUMP_BURNOUT = "슬럼프/번아웃"


class SupportStrategy(str, Enum):
    EMOTIONAL_VALIDATION = "EMOTIONAL_VALIDATION"
    SELF_ACCEPTANCE = "SELF_ACCEPTANCE"
    PSYCHOLOGICAL_RELIEF = "PSYCHOLOGICAL_RELIEF"
    PERSPECTIVE_SHIFT = "PERSPECTIVE_SHIFT"
    GROUNDING_GUIDANCE = "GROUNDING_GUIDANCE"
    HOPE_MOTIVATION = "HOPE_MOTIVATION"
    SOCIAL_CONNECTION = "SOCIAL_CONNECTION"


class ActionDirection(str, Enum):
    STOP = "STOP"
    START = "START"
    KEEP = "KEEP"
    CHANGE = "CHANGE"


class ActionTarget(str, Enum):
    CONSUMPTION = "CONSUMPTION"
    CONTENTS = "CONTENTS"
    COMMUNICATION = "COMMUNICATION"
    RECORDING = "RECORDING"
    ACTIVITY = "ACTIVITY"
    SMALL_ACCOMPLISHMENT = "SMALL_ACCOMPLISHMENT"
    PLANNING = "PLANNING"
    ROUTINE = "ROUTINE"


SCHEMA_VERSION = "v2"
EMOTION_LABELS = tuple(item.value for item in Emotion)
SITUATION_LABELS = tuple(item.value for item in Situation)
SITUATION_DEFINITIONS = {
    Situation.FAILURE_SHORTFALL.value: (
        "시험·지원·심사·평가·도전·목표처럼 결과가 명확한 사건에서 기대한 "
        "기준에 미치지 못하거나 탈락·불합격·거절·실패한, 이미 발생한 결과 "
        "사건이 현재 고민의 직접적인 촉발점인 문제"
    ),
    Situation.ROMANCE_LOVE.value: (
        "연인·배우자·호감 대상과의 애정, 친밀감, 정서적 거리, 관계 형성·유지·"
        "갈등·이별처럼 로맨틱 관계 자체가 핵심인 문제"
    ),
    Situation.FAMILY.value: (
        "부모·자녀·형제자매·배우자 등 가족 구성원과의 가정생활, 돌봄, 양육, "
        "부양, 역할, 책임, 세대 갈등이 핵심인 문제"
    ),
    Situation.FRIENDS_ACQUAINTANCES.value: (
        "친구·동료·선후배·이웃·동호회 구성원 등 구체적인 비가족·비연애 "
        "관계의 갈등, 소외, 거리감, 비교, 관계 유지가 핵심인 문제"
    ),
    Situation.SOCIETY_WORLD.value: (
        "개인 간 관계를 넘어 사회 제도, 경쟁 구조, 차별, 불평등, 조직·세대 "
        "문화, 기술 변화, 사회 분위기 같은 구조적 환경이 핵심 원인인 문제"
    ),
    Situation.MONEY_ECONOMY.value: (
        "수입, 지출, 부채, 생활비, 주거비, 저축, 소비, 경제적 안정, 생계 기반 "
        "등 금전 자체가 핵심인 문제"
    ),
    Situation.HEALTH_BODY.value: (
        "질병, 통증, 수면, 피로, 체력, 외모, 신체 변화, 정신건강 증상 등 몸과 "
        "건강 상태 자체가 핵심인 문제"
    ),
    Situation.CHALLENGE_CHANGE.value: (
        "새로운 환경, 역할, 진로, 직업, 거주지, 관계 방식으로 이동하거나 "
        "전환하는 과정의 적응과 불확실성이 핵심인 문제"
    ),
    Situation.LOSS.value: (
        "죽음, 확정된 이별, 관계 단절, 중요한 대상·기회·역할·소속의 소멸처럼 "
        "이미 발생한 잃음과 그 이후의 빈자리·애도·적응이 핵심인 문제"
    ),
    Situation.TIME_AGE.value: (
        "시간이 지나고 있다는 사실, 나이와 생애 단계, 늦었다는 인식, 시간 "
        "부족, 기회를 놓칠 것 같은 시간적 압박 자체가 핵심인 문제"
    ),
    Situation.SELF_IDENTITY.value: (
        "자기 가치, 정체성, 삶의 의미, 가치관, 자신이 원하는 삶과 방향처럼 "
        "자기 자신에 관한 질문 자체가 핵심인 문제"
    ),
    Situation.TASK_ACHIEVEMENT.value: (
        "학업, 업무, 취업 준비, 프로젝트, 성과, 생산성, 목표 실행처럼 해야 할 "
        "일의 수행과 성취 과정 자체가 핵심인 문제"
    ),
    Situation.SLUMP_BURNOUT.value: (
        "장기간 반복된 부담, 과로, 긴장으로 에너지, 의욕, 집중력, 정서적 "
        "여력이 지속적으로 소진된 상태가 핵심인 문제"
    ),
}
SUPPORT_STRATEGIES = tuple(item.value for item in SupportStrategy)
ACTION_DIRECTIONS = tuple(item.value for item in ActionDirection)
ACTION_TARGETS = tuple(item.value for item in ActionTarget)


def _unexpected_keys(value: dict[str, Any], expected: set[str], field: str) -> list[str]:
    extra = sorted(set(value) - expected)
    missing = sorted(expected - set(value))
    errors = [f"missing {field}.{key}" for key in missing]
    errors.extend(f"unexpected {field}.{key}" for key in extra)
    return errors


def _validate_primary_secondary(
    value: Any,
    allowed: tuple[str, ...],
    field: str,
) -> list[str]:
    if not isinstance(value, dict):
        return [f"{field} must be an object"]
    errors = _unexpected_keys(value, {"primary", "secondary"}, field)
    primary = value.get("primary")
    secondary = value.get("secondary")
    if primary not in allowed:
        errors.append(f"invalid {field}.primary: {primary!r}")
    if secondary is not None and secondary not in allowed:
        errors.append(f"invalid {field}.secondary: {secondary!r}")
    if primary and secondary and primary == secondary:
        errors.append(f"{field}.primary and {field}.secondary must differ")
    return errors


def validate_understanding(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return ["understanding must be an object"]
    errors = _unexpected_keys(payload, {"summary", "emotion", "situation"}, "understanding")
    summary = payload.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        errors.append("summary must be a non-empty string")
    errors.extend(_validate_primary_secondary(payload.get("emotion"), EMOTION_LABELS, "emotion"))
    errors.extend(_validate_primary_secondary(payload.get("situation"), SITUATION_LABELS, "situation"))
    return errors


def validate_intervention(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return ["intervention must be an object"]
    errors = _unexpected_keys(payload, {"support_strategy", "actions"}, "intervention")
    strategy = payload.get("support_strategy")
    if strategy not in SUPPORT_STRATEGIES:
        errors.append(f"invalid support_strategy: {strategy!r}")

    actions = payload.get("actions")
    if not isinstance(actions, list):
        errors.append("actions must be a list")
        return errors
    if not 1 <= len(actions) <= 2:
        errors.append(f"actions must contain 1-2 items: {len(actions)}")
    for index, action in enumerate(actions):
        field = f"actions[{index}]"
        if not isinstance(action, dict):
            errors.append(f"{field} must be an object")
            continue
        errors.extend(_unexpected_keys(action, {"direction", "target", "reason"}, field))
        if action.get("direction") not in ACTION_DIRECTIONS:
            errors.append(f"invalid {field}.direction: {action.get('direction')!r}")
        if action.get("target") not in ACTION_TARGETS:
            errors.append(f"invalid {field}.target: {action.get('target')!r}")
        reason = action.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            errors.append(f"{field}.reason must be a non-empty string")
    return errors


def _json_block(text: str) -> str:
    start = text.find("{")
    if start < 0:
        return ""
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        character = text[index]
        if escaped:
            escaped = False
            continue
        if character == "\\" and in_string:
            escaped = True
            continue
        if character == '"':
            in_string = not in_string
        elif not in_string and character == "{":
            depth += 1
        elif not in_string and character == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    return ""


def parse_json_response(response: str, task: str) -> dict[str, Any]:
    validators = {
        "understanding": validate_understanding,
        "intervention": validate_intervention,
    }
    if task not in validators:
        raise ValueError(f"Unknown v2 task: {task}")
    block = _json_block(response)
    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "task": task,
        "payload": {},
        "json_found": bool(block),
        "json_parse_success": False,
        "valid": False,
        "errors": [],
        "raw_response": response,
    }
    if not block:
        result["errors"] = ["JSON object not found"]
        return result
    try:
        payload = json.loads(re.sub(r",\s*([}\]])", r"\1", block))
    except (json.JSONDecodeError, TypeError) as error:
        result["errors"] = [f"invalid JSON: {error}"]
        return result
    result["json_parse_success"] = True
    result["payload"] = payload
    result["errors"] = validators[task](payload)
    result["valid"] = not result["errors"]
    return result


def parse_understanding_response(response: str) -> dict[str, Any]:
    return parse_json_response(response, "understanding")


def parse_intervention_response(response: str) -> dict[str, Any]:
    return parse_json_response(response, "intervention")


def understanding_response(payload: dict[str, Any]) -> str:
    errors = validate_understanding(payload)
    if errors:
        raise ValueError("; ".join(errors))
    return json.dumps(payload, ensure_ascii=False)


def intervention_response(payload: dict[str, Any]) -> str:
    errors = validate_intervention(payload)
    if errors:
        raise ValueError("; ".join(errors))
    return json.dumps(payload, ensure_ascii=False)
