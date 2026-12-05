package com.comfortforu.data.analysis

object WorryPrompts {

    fun casePrompt(text: String): String = """
        사용자 고민을 분류용으로 일반화해 한문장으로 요약하세요.

        규칙:
        - 핵심 사건, 현재 상태, 핵심 감정을 보존합니다.
        - 실패·상실이 이미 발생했는지 여부를 보존합니다.
        - 연인, 가족, 친구 등 관계 유형은 필요하면 보존합니다.
        - 고유명사, 정확한 숫자·날짜·나이·점수·금액은 제거합니다.
        - 시험명, 직업명, 회사명, 서비스명은 일반적인 표현으로 바꿉니다.
        - 원문에 없는 원인, 진단, 조언을 추가하지 않습니다.
        - 원문을 단순 축약하지 말고 일반적인 심리 상황으로 표현합니다.
        - 1문장으로 작성합니다.
        - 발화에서 알 수 없는 내용은 추론하지 마세요.

        일반화된 상황 설명 한 문장만 작성하세요.
        출력 예시: 시험을 준비하며 예민해진 상황에서 가족의 지속적인 간섭과 관심으로 인해 생활 방식이 존중받지 못한다고 느끼며 답답함을 겪고 있다.

        고민:
        $text
    """.trimIndent()


    fun emotionPrompt(
        text: String,
        labels: Set<String>
    ): String = """
        사용자 고민의 감정을 분류하세요.

        허용 라벨:
        ${labels.joinToString(", ")}

        규칙:
        - primary: 가장 중심적인 감정 1개
        - secondary: primary와 다른 감정이 명확할 때만 선택
        - 애매하거나 약하면 secondary는 null
        - primary와 secondary는 같을 수 없음
        - 원문에 없는 감정을 추측하지 않음
        - 반드시 허용 라벨만 사용

        출력 형식:
        primary|secondary

        예:
        불안|무기력
        불안|null

        다른 설명은 출력하지 마세요.

        고민:
        $text
    """.trimIndent()


    fun situationPrompt(
        text: String,
        labels: Set<String>
    ): String = """
        사용자 고민의 중심 상황을 분류하세요.

        허용 라벨:
        ${labels.joinToString(", ")}

        판단 규칙:
        - 이미 실패 결과가 발생함 → 실패/미달
        - 아직 수행·준비·성과 관리 중 → 과업/성취
        - 연인·배우자와의 친밀감 문제 → 연애/사랑
        - 가족 역할·돌봄·부양 문제 → 가족
        - 비가족 사람과의 관계 → 친구/지인
        - 제도·문화·사회 구조 문제 → 사회/세상
        - 새로운 환경이나 역할로 이동·적응 → 도전/변화
        - 원하는 방향이나 자기 정체성을 모르겠음 → 자아
        - 중요한 대상을 이미 잃음 → 상실
        - 나이·늦었다는 감각·시간 흐름 자체 → 시간/나이
        - 장기간 부담으로 에너지와 수행능력이 고갈됨 → 슬럼프/번아웃
        - 증상이나 건강 상태 자체가 중심 → 건강/신체
        - 경제적 제약 자체가 중심 → 돈/경제

        primary:
        현재 고민을 직접 발생시킨 가장 중심적인 축 1개

        secondary:
        독립적인 두 번째 문제가 명확할 때만 선택
        단순 배경이나 primary의 결과이면 null

        출력 형식:
        primary|secondary

        예:
        과업/성취|슬럼프/번아웃
        가족|null

        "primary", "secondary"라는 단어는 절대 출력하지 마세요.
        실제 허용 라벨 또는 null만 출력하세요.
        다른 설명은 출력하지 마세요.

        고민:
        $text
    """.trimIndent()


    fun behaviorPrompt(text: String): String = """
        사용자의 고민과 지원 전략에 맞는 행동을 1~2개 제안하세요.

        direction:
        STOP: 현재의 해로운 행동을 줄이거나 중단
        START: 새로운 행동 시작
        KEEP: 도움이 되는 현재 행동 유지
        CHANGE: 목표는 유지하고 방법이나 강도를 변경

        target:
        CONSUMPTION | CONTENTS | COMMUNICATION | RECORDING |
        ACTIVITY | SMALL_ACCOMPLISHMENT | PLANNING | ROUTINE

        규칙:
        - 지금 실제로 실행할 수 있는 구체적인 행동이어야 합니다.
        - 서로 같은 행동을 반복해서 제안하지 않습니다.
        - 원문에 없는 상황을 가정하지 않습니다.

        출력:
        {
          "actions": [
            {
              "direction": "START",
              "target": "ROUTINE",
              "content": "...",
              "reason": "..."
            }
          ]
        }

        JSON만 출력하세요.

        고민:
        $text
    """.trimIndent()


    fun solutionPrompt(text: String): String = """
        가장 먼저 필요한 지원 전략 1개를 선택하세요.

        허용 라벨:
        EMOTIONAL_VALIDATION
        SELF_ACCEPTANCE
        PSYCHOLOGICAL_RELIEF
        PERSPECTIVE_SHIFT
        GROUNDING_GUIDANCE
        HOPE_MOTIVATION
        SOCIAL_CONNECTION

        기준:
        - EMOTIONAL_VALIDATION: 감정을 이해하고 인정
        - SELF_ACCEPTANCE: 현재 상태와 자기 자신을 받아들이도록 지원
        - PSYCHOLOGICAL_RELIEF: 부담·긴장·죄책감을 낮춤
        - PERSPECTIVE_SHIFT: 상황을 다른 관점에서 해석
        - GROUNDING_GUIDANCE: 사실·기준·우선순위를 정리
        - HOPE_MOTIVATION: 변화 가능성과 행동 의욕을 높임
        - SOCIAL_CONNECTION: 관계적 연결과 도움 요청을 지원

        규칙:
        - 구체적인 행동이 아니라 현재 심리 상태에 가장 먼저 필요한 지원을 고릅니다.
        - 반드시 허용 라벨 중 하나만 선택합니다.

        출력:
        라벨 하나만 출력하세요.

        예:
        PSYCHOLOGICAL_RELIEF

        다른 설명은 출력하지 마세요.

        고민:
        $text
    """.trimIndent()
}