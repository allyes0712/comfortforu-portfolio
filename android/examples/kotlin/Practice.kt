package com.comfortforu.examples

import com.comfortforu.domain.model.worry.Worry

class Practice {

    fun getWorryText(worry: Worry): String {
        return worry.text
    }

    fun printWorry(worry: String, prefix: String){
        println("${prefix}${worry}")
    }
    fun getSolution(worry: Worry):String{
        return worry.solution ?:"해결 방법 없음"
    }

    fun getAnxiousWorry(worries:List<Worry>): List<String>{
        return worries.filter{"불안" in it.emotions}.map{it.text}
    }

    fun getCommonEmotion(worry1: Worry,worry2: Worry): Set<String>{
        return worry1.emotions intersect worry2.emotions
    }

    //condition 함수에 맞는 것 filter
    fun findWorries(worries:List<Worry>, condition:(Worry)-> Boolean): List<Worry>{
        return worries.filter(condition)
    }

    fun assg1(){
        val worries=sampleWorries
        val anxious=findWorries(worries){"불안" in it.emotions}

        print(anxious.toSet())

    }

    fun printGroupedWorries(){
        val worries =listOf(
          Worry(
              text = "새로운 일을 시작하기 무서워요",
              caseSentence = ".",
              emotions = setOf("불안"),
              situations = setOf("도전"),
              solution = "Courage"
          ),
          Worry(
              text = "계속 미루게 돼요",
              caseSentence = ".",
              emotions = setOf("무기력"),
              situations = setOf("과업"),
              solution = "Motivation"
          ),
          Worry(
              text = "운동을 시작하고 싶어요",
              caseSentence = ".",
              emotions = setOf("의욕"),
              situations = setOf("생활"),
              solution = "Motivation"
          )
      )
        val w=worries.groupBy { it.solution?:"해결방법없음"}
            .mapValues { entry -> entry.value.map{ it.text } }
        println(w)
    }



}

// 독립 실행 예제의 진입점이다.
fun main() = Practice().printGroupedWorries()
