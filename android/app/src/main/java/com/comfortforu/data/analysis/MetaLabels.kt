package com.comfortforu.data.analysis

object MetaLabels {
    fun getEmotionLabels(): Set<String>{
        return setOf(
            "불안",
            "무기력",
            "슬픔",
            "분노",
            "좌절",
            "혼란",
            "자책",
            "죄책감",
            "외로움",
            "압박감",
            "후회",
            "수치심",
            "허무",
            "권태",
            "억울함",
            "열등감/비교"
        )
    }

    fun getSituationLabels():Set<String> {
        return setOf(
            "과업/성취",
            "슬럼프/번아웃",
            "친구/지인",
            "자아",
            "돈/경제",
            "연애/사랑",
            "가족",
            "건강/신체",
            "시간/나이",
            "상실",
            "실패/미달",
            "도전/변화",
            "사회/세상"
        )
    }

    fun getSolutionLabels():Set<String> {
        return setOf(
            "EMOTIONAL_VALIDATION",
            "SELF_ACCEPTANCE",
            "PSYCHOLOGICAL_RELIEF",
            "PERSPECTIVE_SHIFT",
            "GROUNDING_GUIDANCE",
            "HOPE_MOTIVATION",
            "SOCIAL_CONNECTION"
        )
    }
}