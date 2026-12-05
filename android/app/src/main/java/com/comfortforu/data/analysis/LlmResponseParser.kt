package com.comfortforu.data.analysis

import android.util.Log
import com.comfortforu.domain.model.worry.ActionResponse
import com.comfortforu.domain.model.worry.WorryAction
import kotlinx.serialization.json.Json

class LlmResponseParser {

    fun parseLabels(
        output: String,
        labels: Set<String>,
        field: String = "labels"
    ): Set<String> {
        val parts = output
            .trim()
            .split("|")
            .map { it.trim() }
        if (parts.size != 2 || parts[0] !in labels ||
            (parts.getOrNull(1) != "null" && parts.getOrNull(1) !in labels) ||
            parts[0] == parts.getOrNull(1)) {
            logParseFailure(field, "Expected allowed primary|secondary labels (secondary may be null)")
        }
        return parts
            .filter {
                it != "null" && it in labels
            }
            .toSet()
    }

    fun parseSolution(
        output: String,
        labels: Set<String>
    ): String? {
        val trimmedOutput = output.trim()
        val solution = labels.firstOrNull { label ->
            label in trimmedOutput
        }
        if (solution == null || trimmedOutput != solution) {
            logParseFailure("solution", "Expected exactly one allowed label")
        }
        return solution
    }

    fun parseActions(
        output: String
    ): List<WorryAction> {

        val json = extractJsonObject(output)
        if (json == null) {
            logParseFailure("actions", "JSON object missing or incomplete")
            return emptyList()
        }

        return runCatching {
            Json.decodeFromString<ActionResponse>(
                json
            ).actions
        }.getOrElse { error ->
            logParseFailure("actions", "Invalid action JSON (${error.javaClass.simpleName})")
            emptyList()
        }
    }

    private fun logParseFailure(field: String, reason: String) {
        Log.w("LlmResponseParser", "LLM parse failure: field=$field, reason=$reason")
    }

    private fun extractJsonObject(
        output: String
    ): String? {

        val start = output.indexOf('{')
        val end = output.lastIndexOf('}')

        if (
            start == -1 ||
            end == -1 ||
            start >= end
        ) {
            return null
        }

        return output.substring(
            start,
            end + 1
        )
    }
}
