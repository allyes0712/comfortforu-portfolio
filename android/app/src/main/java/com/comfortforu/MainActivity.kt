package com.comfortforu

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.tooling.preview.Preview
import com.comfortforu.ui.ComfortApp
import com.comfortforu.ui.recommendation.RecommendationViewModel
import com.comfortforu.ui.recommendation.RecommendationUiState
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.comfortforu.ui.theme.ComfortforUTheme
import com.comfortforu.domain.model.notebook.WorryTicket
import kotlinx.serialization.json.Json
import kotlinx.serialization.encodeToString

class MainActivity : ComponentActivity() {
    private val recommendationViewModel: RecommendationViewModel by viewModels()
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            val state by recommendationViewModel.state.collectAsStateWithLifecycle()
            val notebook = recommendationViewModel.notebook
            val notebookState by notebook.state.collectAsStateWithLifecycle()
            ComfortforUTheme(fontName = state.selectedFont) {
                var pendingExport by rememberSaveable { mutableStateOf<String?>(null) }
                val imageSaver = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("image/png")) { uri ->
                    val ticket = pendingExport?.let { Json.decodeFromString<WorryTicket>(it) }
                    if (uri != null && ticket != null) recommendationViewModel.exportTicket(ticket, uri)
                    pendingExport = null
                }
                val modelPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
                    uri?.let { recommendationViewModel.importModel(it) }
                }
                val projectorPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
                    uri?.let { recommendationViewModel.importModel(it, projector = true) }
                }
                val photoPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
                    uri?.let(recommendationViewModel::selectPhoto)
                }
                ComfortApp(
                        onImportProjector = { projectorPicker.launch(arrayOf("*/*")) },
                        onPickPhoto = { photoPicker.launch("image/*") },
                        onRemovePhoto = { recommendationViewModel.selectPhoto(null) },
                        onInterpretPhoto = recommendationViewModel::interpretPhoto,
                        onEditProfile = recommendationViewModel::editPhotoProfile,
                        state = state,
                        notebook = notebookState,
                        onInputChange = recommendationViewModel::updateInput,
                        webMailbox = { com.comfortforu.ui.mail.WebMailboxButton(state.input) },
                        onSendBottle = recommendationViewModel::startLetter,
                        onRetryLetter = recommendationViewModel::retryLetter,
                        onReadReply = recommendationViewModel::markReplyRead,
                        onImportModel = { modelPicker.launch(arrayOf("*/*")) },
                        onToggleSaved = notebook::toggleSaved,
                        onExportTicket = { ticket ->
                            pendingExport = Json.encodeToString(ticket)
                            imageSaver.launch("마음해결소_${ticket.id.take(8)}.png")
                        },
                        onDismissNotice = recommendationViewModel::dismissNotice,
                        onDeleteHistory = recommendationViewModel::deleteHistory,
                        onRetryQuotes = notebook::loadQuotes,
                        onRetryHistory = { recommendationViewModel.loadHistory() },
                        onSelectFont = recommendationViewModel::selectFont,
                        onPrepareNotebook = notebook::prepareNames,
                        onRegenerateNotebook = notebook::regenerateNames,
                        onRenameCategory = notebook::rename,
                    )
            }
        }
    }
}

@Preview(showBackground = true)
@Composable
fun RecommendationScreenPreview() {
    ComfortforUTheme {
        ComfortApp(RecommendationUiState(), onInputChange = {}, onImportModel = {},
            onToggleSaved = {}, onExportTicket = {}, onDismissNotice = {},
            onDeleteHistory = {}, onRetryQuotes = {}, onRetryHistory = {})
    }
}
