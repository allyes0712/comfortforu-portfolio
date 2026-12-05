package com.comfortforu.domain.model.worry

import kotlinx.serialization.Serializable

@Serializable
data class WorryAction(
    val direction: Behavior,
    val target: ActionTarget,
    val content: String,
    val reason: String
)

@Serializable
data class ActionResponse(
    val actions: List<WorryAction>
)
