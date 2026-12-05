package com.comfortforu.ui.mail

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.ui.platform.LocalContext
import java.io.File
import java.net.URI
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID

private class UnknownDevice : Exception()

private fun serverOrigin(input: String): String {
    val value = input.trim().removeSuffix("/")
    val uri = URI(if ("://" in value) value else "http://$value")
    val octets = uri.host.orEmpty().split(".").map { it.toIntOrNull() ?: -1 }
    val local = octets.size == 4 && octets.all { it in 0..255 } &&
        (octets[0] in listOf(10, 127) || octets.take(2) == listOf(192, 168) ||
            octets[0] == 172 && octets[1] in 16..31 || octets.take(2) == listOf(169, 254))
    require(local && uri.scheme == "http" && uri.userInfo == null && uri.path.isNullOrEmpty() &&
        uri.query == null && uri.fragment == null && (uri.port == -1 || uri.port in 1..65535)) {
        "PC 화면에 표시된 Wi-Fi IPv4 주소와 포트를 입력해 주세요."
    }
    return "http://${octets.joinToString(".")}:${if (uri.port == -1) 8080 else uri.port}"
}

private suspend fun request(server: String, path: String, token: String? = null, data: JSONObject? = null,
    method: String = if (data == null) "GET" else "PUT") = withContext(Dispatchers.IO) {
    val connection = URL(server + path).openConnection() as HttpURLConnection
    try {
        connection.instanceFollowRedirects = false
        connection.connectTimeout = 5000
        connection.readTimeout = 90000
        connection.requestMethod = method
        token?.let { connection.setRequestProperty("Authorization", "Bearer $it") }
        if (data != null) {
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", "application/json")
            connection.outputStream.use { it.write(data.toString().toByteArray(Charsets.UTF_8)) }
        }
        if (connection.responseCode == 401) throw UnknownDevice()
        if (connection.responseCode !in 200..299) {
            val error = connection.errorStream?.bufferedReader()?.use { JSONObject(it.readText()).optString("error") }
            error(when (error) {
                "content_blocked" -> "유해성 검사에서 편지 전달을 차단했어요. 내용을 수정해 주세요."
                "content_held" -> "해석이 갈릴 수 있는 표현이 있어 편지를 보류했어요. 수정한 뒤 다시 보내 주세요."
                "moderation_unavailable" -> "검사 모델에 연결할 수 없어요. 잠시 후 다시 시도해 주세요."
                else -> "서버에서 요청을 처리하지 못했어요 (HTTP ${connection.responseCode})."
            })
        }
        connection.inputStream.bufferedReader().use { JSONObject(it.readText()) }
    } finally { connection.disconnect() }
}

private suspend fun deviceToken(context: Context, server: String, reset: Boolean = false): String = withContext(Dispatchers.IO) {
    // PC마다 발신자 인증 정보를 자동 발급받아 백업 제외 영역에 보관한다.
    val file = File(context.noBackupFilesDir, "relay-" + UUID.nameUUIDFromBytes(server.toByteArray()))
    if (!reset && file.isFile) file.readText().takeIf { it.isNotBlank() }?.let { return@withContext it }
    val token = request(server, "/relay/devices", data = JSONObject(), method = "POST").getString("token")
    android.util.AtomicFile(file).let { atomic ->
        val output = atomic.startWrite()
        try { output.write(token.toByteArray()); atomic.finishWrite(output) }
        catch (e: Exception) { atomic.failWrite(output); throw e }
    }
    token
}

@Composable
fun WebMailboxButton(draft: String) {
    var open by rememberSaveable { mutableStateOf(false) }
    val context = LocalContext.current
    val settings = remember(context) { context.getSharedPreferences("relay-address", Context.MODE_PRIVATE) }
    var address by rememberSaveable { mutableStateOf(settings.getString("server", "").orEmpty()) }
    var text by rememberSaveable { mutableStateOf("") }
    var id by rememberSaveable { mutableStateOf(UUID.randomUUID().toString()) }
    var notice by rememberSaveable { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var messages by remember { mutableStateOf(listOf<Pair<String, String?>>()) }
    val scope = rememberCoroutineScope()

    var permitted by remember { mutableStateOf(Build.VERSION.SDK_INT < 37 ||
        context.checkSelfPermission(Manifest.permission.ACCESS_LOCAL_NETWORK) == PackageManager.PERMISSION_GRANTED) }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        permitted = it
        if (!it) notice = "같은 Wi-Fi의 PC에 연결하려면 근처 기기 권한을 허용해 주세요."
    }
    fun runTask(action: suspend (String, String) -> Unit) {
        if (busy) return
        busy = true
        scope.launch {
            try {
                val server = serverOrigin(address)
                settings.edit().putString("server", server).apply()
                val token = deviceToken(context, server)
                try { action(server, token) }
                catch (_: UnknownDevice) { action(server, deviceToken(context, server, reset = true)) }
            }
            catch (cancel: CancellationException) { throw cancel }
            catch (e: java.io.IOException) { notice = "PC 서버 주소와 두 기기의 Wi-Fi 연결을 확인해 주세요." }
            catch (e: Exception) { notice = e.localizedMessage ?: "요청을 완료하지 못했어요." }
            finally { busy = false }
        }
    }
    suspend fun loadMailbox(server: String, token: String) {
        // 오래된 편지의 답장도 조회할 수 있도록 서버 페이지를 순서대로 읽는다.
        val results = mutableListOf<Pair<String, String?>>()
        var path = "/v1/mailbox"
        while (true) {
            val page = request(server, path, token)
            val letters = page.getJSONArray("letters")
            for (index in 0 until letters.length()) {
                val item = letters.getJSONObject(index)
                if (item.getString("direction") == "sent") results += item.getString("text") to
                    (if (item.isNull("reply")) null else item.getString("reply"))
            }
            if (page.isNull("next_before")) break
            path = "/v1/mailbox?before=" + page.getLong("next_before")
        }
        messages = results
    }

    FilledTonalButton(onClick = {
        if (text.isBlank() && draft.isNotBlank()) text = draft
        open = true
        if (Build.VERSION.SDK_INT >= 37 && !permitted) permission.launch(Manifest.permission.ACCESS_LOCAL_NETWORK)
    }) { Text("웹 편지함") }
    if (!open) return
    AlertDialog(onDismissRequest = { if (!busy) open = false }, title = { Text("웹 편지함") },
        text = { Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(address, {
                address = it; messages = emptyList(); notice = ""; id = UUID.randomUUID().toString()
            }, singleLine = true, enabled = !busy, label = { Text("PC 서버 주소") },
                placeholder = { Text("192.168.1.10:8080") })
            if (!permitted && Build.VERSION.SDK_INT >= 37) {
                TextButton(onClick = { permission.launch(Manifest.permission.ACCESS_LOCAL_NETWORK) }) { Text("근처 기기 권한 허용") }
            }
            OutlinedTextField(text, { if (it.length <= 4000) { text = it; id = UUID.randomUUID().toString() } },
                minLines = 2, maxLines = 5, enabled = !busy, label = { Text("웹 수신자에게 공개할 고민") })
            if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
            if (notice.isNotEmpty()) Text(notice)
            OutlinedButton(enabled = !busy && permitted && address.isNotBlank(), onClick = { runTask { server, token ->
                loadMailbox(server, token); notice = if (messages.isEmpty()) "보낸 편지가 없어요." else "편지함을 새로고침했어요."
            } }) { Text("웹 답장 확인") }
            messages.forEach { (letter, reply) ->
                HorizontalDivider()
                Text(letter, style = MaterialTheme.typography.bodySmall)
                Text(reply ?: "답장을 기다리고 있어요.")
            }
        } },
        confirmButton = { TextButton(enabled = !busy && permitted && address.isNotBlank() && text.isNotBlank(), onClick = { runTask { server, token ->
            val body = text.trim()
            // 같은 요청은 같은 ID로 재시도해 연결이 끊겨도 중복 편지가 생기지 않는다.
            request(server, "/v1/letters/$id", token, JSONObject().put("share", true).put("text", body))
            messages = listOf(body to null) + messages
            text = ""; id = UUID.randomUUID().toString(); notice = "웹 편지함에 도착했어요."
        } }) { Text("웹으로 보내기") } },
        dismissButton = { TextButton(enabled = !busy, onClick = { open = false }) { Text("닫기") } })
}
