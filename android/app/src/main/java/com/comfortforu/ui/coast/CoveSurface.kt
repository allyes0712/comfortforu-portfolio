package com.comfortforu.ui.coast

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.runtime.remember
import android.content.Context
import android.view.TextureView
import androidx.compose.runtime.Composable
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.example.chatagent.platform.rendering3d.engine.FilamentRenderer
import com.google.android.filament.Filament
import com.google.android.filament.gltfio.Gltfio

internal class CoveSurface(context: Context, private val coast: CoveScene) : TextureView(context), Runnable, LifecycleEventObserver {
    private val renderer = FilamentRenderer(coast)
    private var running = false
    private var lifecycle: Lifecycle? = null
    init {
        Filament.init()
        Gltfio.init()
        renderer.init(context, this)
    }
    fun observe(next: Lifecycle) {
        if (lifecycle === next) return
        lifecycle?.removeObserver(this)
        pause()
        lifecycle = next
        next.addObserver(this)
    }

    override fun onStateChanged(source: LifecycleOwner, event: Lifecycle.Event) {
        when (event) {
            Lifecycle.Event.ON_RESUME -> resume()
            Lifecycle.Event.ON_PAUSE -> pause()
            else -> Unit
        }
    }

    private fun resume() {
        if (!running) { running = true; postOnAnimation(this) }
    }
    private fun pause() {
        running = false
        removeCallbacks(this)
        renderer.pause()
    }
    override fun run() {
        if (running) { renderer.render(); postOnAnimation(this) }
    }
    fun pick(x: Float, y: Float, selected: (String) -> Unit) {
        // A center tap resolves immediately even while the GPU is presenting translucent water.
        if (!running || width <= 0 || height <= 0) return
        val center = coast.bottleCenterAt(x / width, y / height)
        if (center != null) selected(center)
        else renderer.pick(x,y) { entity -> coast.owner(entity)?.let(selected) }
    }
    fun close() {
        lifecycle?.removeObserver(this)
        lifecycle = null
        pause()
        renderer.release()
    }
}

@Composable
internal fun NativeCove(scene: CoveScene, onSurfaceChanged: (CoveSurface?) -> Unit) {
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    // 실제 View가 만들어질 때 엔진을 할당하고 Compose가 그 View를 반환할 때 네이티브 자원까지 해제한다.
    Box(Modifier.fillMaxSize()) {
        AndroidView(
            factory = { context -> CoveSurface(context, scene).also(onSurfaceChanged) },
            onReset = null,
            update = { it.observe(lifecycle) },
            onRelease = { surface ->
                onSurfaceChanged(null)
                surface.close()
            },
            modifier = Modifier.fillMaxSize(),
        )
        val star = remember { Path() }
        Canvas(Modifier.fillMaxSize()) {
            // 조명이나 터치 영역을 늘리지 않고 유리 표면의 순간적인 반사만 네 갈래로 그린다.
            scene.glintFrame.intValue
            scene.forEachGlint { glint ->
                val x = glint.x * size.width
                val y = glint.y * size.height
                val r = glint.radius * size.height
                val core = r * .16f
                star.reset()
                star.moveTo(x, y - r)
                star.lineTo(x + core, y - core)
                star.lineTo(x + r * .8f, y)
                star.lineTo(x + core, y + core)
                star.lineTo(x, y + r)
                star.lineTo(x - core, y + core)
                star.lineTo(x - r * .8f, y)
                star.lineTo(x - core, y - core)
                star.close()
                drawPath(star, Color(0xFFE2F6FF), alpha = glint.alpha)
            }
        }
    }
}
