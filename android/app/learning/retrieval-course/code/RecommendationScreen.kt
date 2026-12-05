package com.comfortforu.learning.retrieval

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
fun RecommendationScreen(
    recommend: (String) -> List<Recommendation>,
    modifier: Modifier = Modifier,
) {
    var input by remember { mutableStateOf("") }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var results by remember { mutableStateOf(emptyList<Recommendation>()) }
    val scope = rememberCoroutineScope()

    Column(modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        OutlinedTextField(input, { input = it }, label = { Text("지금의 걱정") },
            modifier = Modifier.fillMaxWidth(), enabled = !loading)
        Button(enabled = !loading && input.isNotBlank(), onClick = {
            val submitted = input.trim()
            scope.launch {
                loading = true
                error = null
                results = emptyList()
                try {
                    results = withContext(Dispatchers.Default) { recommend(submitted) }
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (failure: Exception) {
                    error = failure.message ?: "추천을 완료하지 못했습니다."
                } finally {
                    loading = false
                }
            }
        }) { Text("명언 찾기") }
        if (loading) CircularProgressIndicator()
        error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            items(results, key = { it.quote.id }) { result -> Text(result.quote.text) }
        }
    }
}
