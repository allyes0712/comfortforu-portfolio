package com.comfortforu.examples

import com.comfortforu.domain.model.worry.Worry

// 추가: CSV 파싱 전 Kotlin 문법 연습용 데이터
val sampleWorries = listOf(
    Worry(
        text = "공부가 너무 힘들어요.",
        caseSentence = "성과에 대한 부담으로 지쳐 있는 상황",
        emotions = setOf("불안", "무기력"),
        situations = setOf("과업/성취"),
        solution = "Emotional Support"
    ),

    Worry(
        text = "새로운 일을 시작하기 무서워요.",
        caseSentence = "새로운 도전을 앞두고 두려움을 느끼는 상황",
        emotions = setOf("불안", "두려움"),
        situations = setOf("도전"),
        solution = "Courage"
    ),

    Worry(
        text = "계속 미루게 돼요.",
        caseSentence = "해야 할 일을 피하고 미루는 상황",
        emotions = setOf("무기력"),
        situations = setOf("과업/성취"),
        solution = "Motivation"
    )
)
