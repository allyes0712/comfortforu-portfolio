package com.comfortforu.ui.coast

import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.ui.semantics.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.*
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.zIndex
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import kotlin.math.PI
import kotlin.math.sin

private const val OUTGOING = "@out:"
private const val DOCK = "@dock"
private const val PER_BANK = 3
private const val SEND_MILLIS = 7600
private const val ARRIVE_MILLIS = 6800
private enum class Action { FLOAT, ARRIVE, SEND, OPEN }

@Composable
internal fun CoveObjects(ids: List<String>, sealed: Boolean, departures: List<String>, arrivals: List<String>, opening: String?,
    open: (String) -> Unit, launch: () -> Unit, sent: (String) -> Unit, arrived: (String) -> Unit, opened: (String) -> Unit) {
    val scene = remember { CoveScene() }
    var surface by remember { mutableStateOf<CoveSurface?>(null) }
    val timer = rememberInfiniteTransition(label = "물결").animateFloat(0f, 1f,
        infiniteRepeatable(tween(4000, easing = LinearEasing)), label = "물결 위상")
    var foreground by rememberSaveable { mutableIntStateOf(-1) }
    // Keep the slot of each surviving bottle. Reuse the final bottle's slot for the empty glass.
    var previous by rememberSaveable { mutableStateOf(arrayListOf<String>()) }
    var lastOpenedSlot by rememberSaveable { mutableIntStateOf(0) }
    // Outgoing and incoming instances have separate keys even when inference finishes during departure.
    val desired = departures.map { OUTGOING + it } + ids.filterNot { it in departures } +
        (if (sealed || ids.isEmpty() && departures.isEmpty()) listOf(DOCK) else emptyList())
    val slots = remember(previous, desired) {
        val result = previous.map { if (it in desired) it else "" }.toMutableList()
        for (id in desired.filterNot { it in result }) {
            val preferred = if (id == DOCK) lastOpenedSlot else previous.indexOf(DOCK)
            val free = if (result.getOrNull(preferred) == "") preferred else result.indexOf("")
            if (free < 0) result.add(id) else result[free] = id
        }
        ArrayList(result.take(result.indexOfLast { it.isNotEmpty() } + 1))
    }
    SideEffect { if (slots != previous) previous = slots }
    var heading by rememberSaveable { mutableFloatStateOf(1f) }
    val onLaunch by rememberUpdatedState(launch)
    val scroll = rememberScrollState()
    val selectVisible by rememberUpdatedState { id: String ->
        if (!sealed && id in ids && id !in arrivals && opening == null) { foreground = slots.indexOf(id); open(id) }
    }
    BoxWithConstraints(Modifier.fillMaxSize().clipToBounds().testTag("cove-water").pointerInput(surface) {
        // A physical tap asks Filament which visible mesh occupies this pixel, including transparent glass.
        // GPU 결과가 다음 프레임에 도착할 때도 최신 병 목록과 선택 상태를 확인한다.
        detectTapGestures { point -> surface?.pick(point.x, point.y) { id -> selectVisible(id) } }
    }) {
        val width = maxWidth
        val height = maxHeight
        NativeCove(scene) { surface = it }
        val banks = (slots.size + PER_BANK - 1) / PER_BANK
        val density = LocalDensity.current
        LaunchedEffect(sealed, arrivals.firstOrNull()) {
            val target = if (sealed) slots.indexOf(DOCK) else slots.indexOf(arrivals.firstOrNull())
            if (target >= 0) scroll.animateScrollTo(with(density) { width.roundToPx() } * (target / PER_BANK))
        }
        Box(Modifier.horizontalScroll(scroll).width(width * banks).fillMaxHeight()) {
            slots.forEachIndexed { slot, id ->
                if (id.isEmpty()) return@forEachIndexed
                key(slot) {
                    val isDock = id == DOCK
                    val outgoing = id.startsWith(OUTGOING)
                    val isEmpty = isDock && !sealed
                    val action = when {
                        outgoing -> Action.SEND
                        !isDock && opening == id -> Action.OPEN
                        id in arrivals -> Action.ARRIVE
                        else -> Action.FLOAT
                    }
                    val description = when {
                        isEmpty -> "빈 유리병"
                        outgoing -> "떠나는 편지 병"
                        isDock -> "보낼 편지 병"
                        else -> "답장 병 ${ids.indexOf(id) + 1} 열기"
                    }
                    val launchHeading = remember(id) { heading }
                    FloatingBottle(slot, id, width, height, scene, scroll, timer, action, description,
                        isEmpty, isDock, if (outgoing) launchHeading else heading, canOpen = !sealed && !outgoing && !isDock && id !in arrivals && opening == null,
                        front = foreground == slot || opening == id,
                        bringForward = { foreground = slot },
                        onOpen = { foreground = slot; open(id) }, onFinish = {
                            when (action) {
                                Action.SEND -> sent(id.removePrefix(OUTGOING))
                                Action.ARRIVE -> arrived(id)
                                Action.OPEN -> { lastOpenedSlot = slot; opened(id) }
                                else -> Unit
                            }
                        })
                }
            }
        }
        // A short swipe anywhere on the water sends the sealed letter once, on release.
        if (sealed) Box(Modifier.fillMaxSize().pointerInput(Unit) {
            var delta = Offset.Zero
            detectDragGestures(onDragStart = { delta = Offset.Zero }, onDragEnd = {
                val rise = -delta.y
                if (rise >= 18.dp.toPx() && rise > kotlin.math.abs(delta.x)) {
                    heading = if (delta.x < -viewConfiguration.touchSlop) -1f else 1f
                    onLaunch()
                }
            }) { change, pan ->
                change.consume()
                delta += pan
            }
        }.semantics {
            contentDescription = "봉한 병 보내기"
            onClick(label = "병 띄워 보내기") { heading = 1f; onLaunch(); true }
        })

    }
}

@Composable
private fun FloatingBottle(slot: Int, id: String, width: Dp, height: Dp, scene: CoveScene, scroll: ScrollState,
    timer: State<Float>, action: Action, description: String, isEmpty: Boolean, isDock: Boolean,
    heading: Float, canOpen: Boolean, front: Boolean, bringForward: () -> Unit,
    onOpen: () -> Unit, onFinish: () -> Unit) {
    val lane = slot % PER_BANK
    val anchorX = listOf(.49f, .24f, .76f)[lane]
    val anchorY = listOf(.69f, .53f, .59f)[lane]
    val bottleW = (width * .33f).coerceAtMost(175.dp)
    val bottleH = (bottleW * .5f).coerceAtLeast(48.dp)
    // Store the drag relative to this shore, so rotation and layout changes preserve the pose.
    var x by rememberSaveable { mutableFloatStateOf(0f) }
    var y by rememberSaveable { mutableFloatStateOf(0f) }
    var angle by rememberSaveable { mutableFloatStateOf(listOf(0f, -12f, 10f)[lane]) }
    val progress = remember(id, action) { Animatable(0f) }
    val finish by rememberUpdatedState(onFinish)
    LaunchedEffect(id, action) {
        if (action != Action.FLOAT) {
            val motion = when (action) {
                // Evaluate the glide directly, including fractional frames arbitrarily close to 1.
                Action.SEND -> tween<Float>(SEND_MILLIS, easing = Easing { t -> t * (.5f + t * (1.5f - t)) })
                Action.ARRIVE -> tween<Float>(ARRIVE_MILLIS, easing = Easing { t -> t * (2f - t) })
                else -> tween<Float>(450)
            }
            progress.animateTo(1f, motion)
            finish()
        }
    }
    val widthPx = with(LocalDensity.current) { width.toPx() }
    val pose by rememberUpdatedState {
        val voyage = when (action) {
            Action.SEND -> progress.value
            Action.ARRIVE -> 1f-progress.value
            else -> 0f
        }
        BottlePose(slot / PER_BANK + anchorX + x - scroll.value / widthPx, anchorY + y, angle,
            isEmpty, voyage, action == Action.SEND, heading, if (action == Action.OPEN) progress.value else 0f, front)
    }
    DisposableEffect(scene,id) {
        scene.poses[id] = { pose() }
        onDispose { scene.poses.remove(id) }
    }
    Box(Modifier.offset(x = width * (slot / PER_BANK + anchorX + x) - bottleW / 2,
        y = height * (anchorY + y) - bottleH / 2).size(bottleW, bottleH).zIndex(if (front) 1f else 0f)
        .graphicsLayer {
            val wave = sin(2.0 * PI * timer.value + slot).toFloat()
            val distance = when (action) {
                Action.SEND -> progress.value
                Action.ARRIVE -> 1f - progress.value
                else -> 0f
            }
            translationY = 3.dp.toPx() * wave - height.toPx() * .22f * distance
            val lift = if (action == Action.OPEN) progress.value else 0f
            translationY -= 8.dp.toPx() * lift
            rotationZ = angle + wave * 2f
            scaleX = 1f - distance * .92f + lift * .12f
            scaleY = scaleX
            alpha = 1f - distance
        }.testTag(if (isDock) "dock-bottle" else "reply-bottle-$id")
        .pointerInput(id, action, width, height) {
            if (action != Action.FLOAT) return@pointerInput
            val w = width.toPx()
            val h = height.toPx()
            val marginX = bottleW.toPx() / (2 * w)
            fun moveBottle(pan: Offset) {
                bringForward()
                // Pointer deltas are bottle-local. Move along the finger even when the glass is rotated.
                val radians = Math.toRadians(angle.toDouble())
                val dx = (pan.x * kotlin.math.cos(radians) - pan.y * sin(radians)).toFloat()
                val dy = (pan.x * sin(radians) + pan.y * kotlin.math.cos(radians)).toFloat()
                x = (x + dx / w).coerceIn(marginX-anchorX, 1f-marginX-anchorX)
                y = (y + dy / h).coerceIn(.46f-anchorY, .83f-anchorY)
            }
            detectTransformGestures { _, pan, _, rotation ->
                moveBottle(pan)
                angle = (angle + rotation) % 360f

            }
        }.semantics {
            contentDescription = description
            if (canOpen) {
                role = Role.Button
                onClick { onOpen(); true }
            }
        })
}
