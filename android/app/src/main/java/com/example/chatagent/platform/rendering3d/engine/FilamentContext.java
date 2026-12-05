package com.example.chatagent.platform.rendering3d.engine;

import com.google.android.filament.Camera;
import com.google.android.filament.Engine;
import com.google.android.filament.Renderer;
import com.google.android.filament.Scene;
import com.google.android.filament.View;

public class FilamentContext {
    public final Engine engine;
    public final Renderer renderer;
    public final Scene scene;
    public final View view;
    public final Camera camera;

    public final GlbModelLoader modelLoader;

    public FilamentContext(
            Engine engine,
            Renderer renderer,
            Scene scene,
            View view,
            Camera camera,
            GlbModelLoader modelLoader
    ) {
        this.engine = engine;
        this.renderer = renderer;
        this.scene = scene;
        this.view = view;
        this.camera = camera;
        this.modelLoader = modelLoader;
    }
}
