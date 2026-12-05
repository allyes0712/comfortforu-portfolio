package com.example.chatagent.platform.rendering3d.engine;

import android.content.Context;
import android.util.Log;
import android.os.Handler;
import android.os.Looper;
import android.view.Surface;
import android.view.TextureView;

import com.google.android.filament.Camera;
import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.Renderer;
import com.google.android.filament.Scene;
import com.google.android.filament.SwapChain;
import com.google.android.filament.View;
import com.google.android.filament.Viewport;
import com.google.android.filament.android.UiHelper;

public class FilamentRenderer {
    // At low map zoom in portrait, the tilted ground at the top of the screen
    // can be over 5,000 world units from the camera. Keep the far plane beyond
    // the full route-ground mesh so the visible 3D area stays centered.
    private static final double FAR_CLIP_DISTANCE = 30_000.0;

    private final Scene3D scene3D;

    private Engine engine;
    private Renderer renderer;
    private Scene scene;
    private View view;
    private Camera camera;
    private SwapChain swapChain;
    private UiHelper uiHelper;

    private GlbModelLoader modelLoader;
    private FilamentContext filamentContext;

    private boolean released = false;
    private long lastFrameNanos = 0L;
    private int viewportWidth = 0;
    private int viewportHeight = 0;

    public FilamentRenderer(Scene3D scene3D) {
        this.scene3D = scene3D;
    }

    public void init(Context context, TextureView textureView) {
        Log.d("FilamentRenderer", "init called");

        released = false;

        engine = Engine.create();
        renderer = engine.createRenderer();
        scene = engine.createScene();
        view = engine.createView();

        int cameraEntity = EntityManager.get().create();
        camera = engine.createCamera(cameraEntity);

        view.setScene(scene);
        view.setCamera(camera);
        view.setBlendMode(View.BlendMode.TRANSLUCENT);
        view.setShadowingEnabled(true);
        view.setShadowType(View.ShadowType.PCF);

        Renderer.ClearOptions options = renderer.getClearOptions();
        options.clear = true;
        options.clearColor = new float[]{0f, 0f, 0f, 0f};
        renderer.setClearOptions(options);

        modelLoader = new GlbModelLoader(engine, scene);

        filamentContext = new FilamentContext(
                engine,
                renderer,
                scene,
                view,
                camera,
                modelLoader
        );

        setupSurface(textureView);

        scene3D.setup(context, filamentContext);
    }

    private void setupSurface(TextureView textureView) {
        uiHelper = new UiHelper(UiHelper.ContextErrorPolicy.DONT_CHECK);
        uiHelper.setOpaque(false);

        uiHelper.setRenderCallback(new UiHelper.RendererCallback() {
            @Override
            public void onNativeWindowChanged(Surface surface) {
                if (released || engine == null) return;

                if (swapChain != null) {
                    engine.destroySwapChain(swapChain);
                    swapChain = null;
                }

                swapChain = engine.createSwapChain(
                        surface,
                        uiHelper.getSwapChainFlags()
                );
            }

            @Override
            public void onDetachedFromSurface() {
                if (engine != null && swapChain != null) {
                    engine.destroySwapChain(swapChain);
                    engine.flushAndWait();
                    swapChain = null;
                }
            }

            @Override
            public void onResized(int width, int height) {
                Log.d("FilamentRenderer", "resized = " + width + " x " + height);

                viewportWidth = width;
                viewportHeight = height;

                if (view == null || camera == null || width == 0 || height == 0) return;

                view.setViewport(new Viewport(0, 0, width, height));

                camera.setProjection(
                        45.0,
                        (double) width / (double) height,
                        0.1,
                        FAR_CLIP_DISTANCE,
                        Camera.Fov.VERTICAL
                );
                scene3D.onResize(width, height);
            }
        });

        uiHelper.attachTo(textureView);
    }

    public int getViewportWidth() {
        return viewportWidth;
    }

    public int getViewportHeight() {
        return viewportHeight;
    }

    public void onTouchDown(float screenX, float screenY) {
        if (scene3D != null) scene3D.onTouchDown(screenX, screenY);
    }

    public void onTouchMove(float screenX, float screenY, float deltaX, float deltaY) {
        if (scene3D != null) scene3D.onTouchMove(screenX, screenY, deltaX, deltaY);
    }

    public void onTouchUp(float screenX, float screenY, float velocityX, float velocityY) {
        if (scene3D != null) scene3D.onTouchUp(screenX, screenY, velocityX, velocityY);
    }

    public void onTap(float screenX, float screenY) {
        if (scene3D != null) scene3D.onTap(screenX, screenY);
    }

    /** Returns the renderable selected by Filament at this TextureView touch position. */
    public void pick(float screenX, float screenY, java.util.function.IntConsumer onPicked) {
        if (released || view == null || viewportWidth <= 0 || viewportHeight <= 0) return;
        int x = Math.max(0, Math.min(viewportWidth - 1, Math.round(screenX)));
        int y = Math.max(0, Math.min(viewportHeight - 1, viewportHeight - 1 - Math.round(screenY)));
        view.pick(x, y, new Handler(Looper.getMainLooper()), result -> {
            if (!released) onPicked.accept(result.renderable);
        });
    }

    public void onLongPress(float screenX, float screenY) {
        if (scene3D != null) scene3D.onLongPress(screenX, screenY);
    }

    public void render() {
        if (released) return;
        if (engine == null || renderer == null || view == null || swapChain == null) return;
        if (uiHelper == null || !uiHelper.isReadyToRender()) return;

        long now = System.nanoTime();

        float deltaSeconds = 0f;
        if (lastFrameNanos != 0L) {
            deltaSeconds = (now - lastFrameNanos) / 1_000_000_000f;
        }
        lastFrameNanos = now;

        scene3D.update(deltaSeconds);

        if (renderer.beginFrame(swapChain, now)) {
            renderer.render(view);
            renderer.endFrame();
        }
    }

    /** Do not advance scene animations by the time spent in another app, such as Camera. */
    public void pause() {
        lastFrameNanos = 0L;
    }

    public void release() {
        released = true;

        scene3D.release();

        if (uiHelper != null) {
            uiHelper.detach();
            uiHelper = null;
        }

        if (modelLoader != null) {
            modelLoader.release();
            modelLoader = null;
        }

        if (swapChain != null && engine != null) {
            engine.destroySwapChain(swapChain);
            swapChain = null;
        }

        if (engine != null) {
            // The camera entity belongs to this viewport, including when returning to the coast.
            int cameraEntity = camera.getEntity();
            engine.destroyView(view);
            engine.destroyRenderer(renderer);
            engine.destroyScene(scene);
            engine.destroyCameraComponent(cameraEntity);
            EntityManager.get().destroy(cameraEntity);
            engine.destroy();
            engine = null;
        }

        renderer = null;
        scene = null;
        view = null;
        camera = null;
        filamentContext = null;
    }
}
