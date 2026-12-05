package com.comfortforu.ui

fun labelName(value: String): String = when (value) {
    "KEEP" -> "유지"; "START" -> "시작"; "STOP" -> "중단"; "CHANGE" -> "변화"
    "Hope Induction" -> "희망 북돋기"; "Motivation" -> "동기 부여"
    "Normative Guidance" -> "방향 안내"; "Reality Check" -> "현실 점검"
    "Isolation Relief", "SOCIAL_CONNECTION" -> "관계와 연결"
    "Perspective Shift", "PERSPECTIVE_SHIFT" -> "관점 전환"
    "Psychological Relief", "PSYCHOLOGICAL_RELIEF" -> "심리적 안정"
    "Self-Acceptance", "SELF_ACCEPTANCE" -> "자기 수용"
    "Emotional Validation", "EMOTIONAL_VALIDATION" -> "감정 공감"
    "HOPE_MOTIVATION" -> "희망과 동기"
    "GROUNDING_GUIDANCE" -> "현실과 방향 안내"
    else -> value
}
