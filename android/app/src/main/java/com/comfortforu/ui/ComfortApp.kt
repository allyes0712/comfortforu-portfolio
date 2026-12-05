package com.comfortforu.ui

import com.comfortforu.ui.notebook.NotebookScreen
import com.comfortforu.ui.notebook.NotebookUiState
import com.comfortforu.ui.coast.CoastScreen
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import com.comfortforu.R
import com.comfortforu.domain.model.notebook.WorryTicket
import com.comfortforu.ui.recommendation.RecommendationUiState
import com.comfortforu.ui.quotes.QuotesScreen
import com.comfortforu.ui.history.HistoryScreen
import com.comfortforu.ui.settings.SettingsScreen

private enum class Destination(val title: String, val icon: Int) {
    COAST("물가", R.drawable.ic_bottle), QUOTES("명언", R.drawable.ic_quotes),
    HISTORY("기록", R.drawable.ic_history), NOTEBOOK("공책", R.drawable.ic_notebook),
    SETTINGS("설정", R.drawable.ic_settings)
}

@Composable
fun ComfortApp(
    state: RecommendationUiState,
    onInputChange: (String) -> Unit,
    onImportModel: () -> Unit,
    onToggleSaved: (WorryTicket) -> Unit,
    onExportTicket: (WorryTicket) -> Unit,
    onDismissNotice: () -> Unit,
    onDeleteHistory: (String) -> Unit,
    onRetryQuotes: () -> Unit,
    onRetryHistory: () -> Unit,
    onSendBottle: suspend () -> String? = { null },
    onReadReply: (String) -> Unit = {},
    onSelectFont: (String) -> Unit = {},
    onPrepareNotebook: () -> Unit = {},
    onRegenerateNotebook: () -> Unit = {},
    onRenameCategory: (String, String) -> Unit = { _, _ -> },
    onRetryLetter: (String) -> Unit = {},
    notebook: NotebookUiState = NotebookUiState(),
    onPickPhoto: () -> Unit = {},
    onRemovePhoto: () -> Unit = {},
    onInterpretPhoto: () -> Unit = {},
    onEditProfile: (String) -> Unit = {},
    onImportProjector: () -> Unit = {},
    webMailbox: @Composable () -> Unit = {},
) {
    var selected by rememberSaveable { mutableStateOf(Destination.COAST.name) }
    // Restore earlier home destinations to the cove after an upgrade.
    val destination = Destination.entries.find { it.name == selected } ?: Destination.COAST
    var letterId by rememberSaveable { mutableStateOf<String?>(null) }
    val pages = rememberSaveableStateHolder()
    val snackbar = remember { SnackbarHostState() }
    val keyboard = LocalSoftwareKeyboardController.current
    LaunchedEffect(selected) { if (selected == Destination.NOTEBOOK.name) onPrepareNotebook() }
    LaunchedEffect(state.notice) { state.notice?.let { snackbar.showSnackbar(it); onDismissNotice() } }
    BackHandler(destination != Destination.COAST) { selected = Destination.COAST.name }
    Scaffold(snackbarHost = { SnackbarHost(snackbar) }, bottomBar = {
        NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
            Destination.entries.forEach { tab ->
                NavigationBarItem(selected = destination == tab,
                    colors = NavigationBarItemDefaults.colors(
                        selectedTextColor = MaterialTheme.colorScheme.onPrimaryContainer,
                        selectedIconColor = MaterialTheme.colorScheme.onPrimaryContainer,
                        indicatorColor = MaterialTheme.colorScheme.primaryContainer),
                    modifier = Modifier.testTag("nav-${tab.name}"),
                    onClick = { keyboard?.hide(); selected = tab.name },
                    icon = { Icon(painterResource(tab.icon), contentDescription = null, modifier = Modifier.size(24.dp)) },
                    label = { Text(tab.title, style = MaterialTheme.typography.labelMedium,
                        fontWeight = if (destination == tab) FontWeight.Bold else FontWeight.Normal) })
            }
        }
    }) { padding ->
        Box(Modifier.fillMaxSize().padding(padding).consumeWindowInsets(padding)) {
            pages.SaveableStateProvider(selected) {
                when (destination) {
                    Destination.COAST -> CoastScreen(state, letterId, onInputChange, webMailbox = webMailbox,
                        onPickPhoto = onPickPhoto, onRemovePhoto = onRemovePhoto, onInterpretPhoto = onInterpretPhoto, onEditProfile = onEditProfile,
                        send = { onSendBottle()?.also { letterId = it } },
                        read = onReadReply, clearSelection = { letterId = null },
                        openSettings = { selected = Destination.SETTINGS.name })
                    Destination.QUOTES -> QuotesScreen(notebook.quotes, notebook.quotesLoading, notebook.quotesError, onRetryQuotes,
                        savedTickets = notebook.savedTickets, canSave = !notebook.notebookBusy, tasteFeed = notebook.tasteFeed,
                        tasteLoading = notebook.tasteLoading, tasteError = notebook.tasteError, onSave = { quote ->
                            onToggleSaved(WorryTicket("quote:${quote.id}", "", quote.text, quote.author, quote.source,
                                "", quote.situations.sorted().firstOrNull() ?: "취향", System.currentTimeMillis()))
                        })
                    Destination.HISTORY -> HistoryScreen(state.history, state.historyLoading, state.historyError,
                        state.loading, onDeleteHistory, onRetryHistory, onRetryLetter = onRetryLetter, onOpenReply = {
                            letterId = it
                            selected = Destination.COAST.name
                        })
                    Destination.NOTEBOOK -> NotebookScreen(notebook, onToggleSaved, onExportTicket, modelBusy = state.loading,
                        onRenameCategory = onRenameCategory, onRetryNames = onRegenerateNotebook, onRetryLoad = onRetryQuotes)
                    Destination.SETTINGS -> SettingsScreen(state, onImportModel, onSelectFont = onSelectFont, onImportProjector = onImportProjector)
                }
            }
        }
    }
}
