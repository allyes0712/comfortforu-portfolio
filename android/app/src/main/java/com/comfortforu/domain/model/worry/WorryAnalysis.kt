package com.comfortforu.domain.model.worry


data class WorryAnalysis(
    val case: String,
    val emotions:Set<String>,
    val situations:Set<String>,
    val solution:String?,
    val actions:List<WorryAction>
)
