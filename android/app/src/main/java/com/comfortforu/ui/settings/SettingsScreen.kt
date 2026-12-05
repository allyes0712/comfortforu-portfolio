package com.comfortforu.ui.settings

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectable
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.Modifier
import com.comfortforu.ui.components.ScreenTopBar
import androidx.compose.ui.unit.dp
import com.comfortforu.ui.recommendation.RecommendationUiState
import com.comfortforu.data.settings.AppFonts

@Composable
fun SettingsScreen(state: RecommendationUiState, onImportModel: () -> Unit, modifier: Modifier = Modifier,
    onSelectFont: (String) -> Unit = {}, onImportProjector: () -> Unit = {}) {
    var fontPickerOpen by rememberSaveable { mutableStateOf(false) }
    Column(modifier.fillMaxSize()) {
        ScreenTopBar("설정")
        LazyColumn(Modifier.weight(1f).testTag("settings-list"), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(24.dp)) {
            item {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text("명언 추천 모델", style = MaterialTheme.typography.titleLarge)
                        Text(state.modelName ?: "선택된 모델이 없습니다.")
                        Text("기기에서 실행 가능한 GGUF 생성 모델을 선택해 주세요. 가져온 모델은 앱을 다시 열어도 유지됩니다.")
                        Text("공책 모음 이름도 현재 불러온 모델로 만들어요. 모델을 변경하면 자동 생성된 이름을 새 모델로 갱신해요.",
                            style = MaterialTheme.typography.bodyMedium)
                        if (state.importingModel) LinearProgressIndicator(Modifier.fillMaxWidth())
                        state.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                        Button(onClick = onImportModel, enabled = !state.loading && !state.photoBusy, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
                            Text(if (state.importingModel) "가져오는 중…" else if (state.modelReady) "모델 변경" else "GGUF 모델 가져오기")
                        }
                        Text(state.projectorName ?: "사진 해석용 mmproj를 선택해 주세요.")
                        OutlinedButton(onClick = onImportProjector, enabled = state.modelReady && !state.loading && !state.photoBusy) {
                            Text("mmproj 가져오기")
                        }
                    }
                }
            }
            item {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text("앱 글꼴", style = MaterialTheme.typography.titleLarge)
                        Text(AppFonts.displayName(state.selectedFont), modifier = Modifier.testTag("selected-font"))
                        Text("오늘의 마음을 천천히 들여다보세요.\nAa Bb 123", style = MaterialTheme.typography.bodyLarge)
                        Text("화면과 저장하는 영수증 이미지에 적용됩니다. 앱을 다시 열어도 선택한 글꼴을 유지해요.",
                            style = MaterialTheme.typography.bodyMedium)
                        Button(onClick = { fontPickerOpen = true }, enabled = !state.fontSaving,
                            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).testTag("font-selector")) {
                            Text(if (state.fontSaving) "글꼴 적용 중…" else "글꼴 변경")
                        }
                    }
                }
            }
            item { Text("고민과 추출 라벨은 History에 자동 저장됩니다. 마음에 드는 영수증은 스크랩해서 공책에 모아둘 수 있어요.",
                style = MaterialTheme.typography.bodyMedium) }
        }
    }
    if (fontPickerOpen) AlertDialog(onDismissRequest = { fontPickerOpen = false }, title = { Text("앱 글꼴 선택") },
        text = {
            LazyColumn(Modifier.heightIn(max = 360.dp).testTag("font-options")) {
                items(listOf(AppFonts.SYSTEM) + state.availableFonts, key = { it }) { name ->
                    Row(Modifier.fillMaxWidth().heightIn(min = 48.dp).selectable(selected = state.selectedFont == name, role = Role.RadioButton,
                        onClick = { onSelectFont(name); fontPickerOpen = false }).testTag("font-option-$name")
                        .padding(vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                        RadioButton(selected = state.selectedFont == name, onClick = null)
                        Text(AppFonts.displayName(name), Modifier.padding(start = 8.dp))
                    }
                }
            }
        }, confirmButton = {
            TextButton(onClick = { fontPickerOpen = false }, colors = ButtonDefaults.textButtonColors(
                contentColor = MaterialTheme.colorScheme.onPrimaryContainer)) { Text("닫기") }
        })
}
