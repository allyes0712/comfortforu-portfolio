package com.example.chatagent.platform.rendering3d.engine;

import com.google.android.filament.Engine;
import com.google.android.filament.TransformManager;
import com.google.android.filament.gltfio.Animator;
import com.google.android.filament.gltfio.FilamentAsset;

public class GlbModel {
    private final Engine engine;
    private final FilamentAsset asset;
    private final Animator animator;

    public GlbModel(Engine engine, FilamentAsset asset) {
        this.engine = engine;
        this.asset = asset;
        this.animator = asset.getInstance().getAnimator();
    }

    public FilamentAsset getAsset() {
        return asset;
    }

    public Animator getAnimator() {
        return animator;
    }

    public int getAnimationCount() {
        return animator != null ? animator.getAnimationCount() : 0;
    }

    public String getAnimationName(int index) {
        return animator != null && animator.getAnimationCount() > index ? animator.getAnimationName(index) : "";
    }

    public int findAnimationIndexContaining(String namePart) {
        if (animator == null || namePart == null) return -1;

        for (int i = 0; i < animator.getAnimationCount(); i++) {
            String name = animator.getAnimationName(i);
            if (name != null && name.toLowerCase(java.util.Locale.ROOT)
                    .contains(namePart.toLowerCase(java.util.Locale.ROOT))) {
                return i;
            }
        }
        return -1;
    }

    public float getAnimationDuration(int index) {
        return animator != null && animator.getAnimationCount() > index ? animator.getAnimationDuration(index) : 0f;
    }

    public void setTransform(float[] matrix) {
        int root = asset.getRoot();

        TransformManager tm = engine.getTransformManager();
        tm.setTransform(
                tm.getInstance(root),
                matrix
        );
    }

    public void playLoop(int index, float elapsedSeconds) {
        if (animator == null || animator.getAnimationCount() <= index) return;

        float duration = animator.getAnimationDuration(index);
        float time = duration > 0f ? elapsedSeconds % duration : elapsedSeconds;

        animator.applyAnimation(index, time);
        animator.updateBoneMatrices();
    }

    public void setPoseTime(int index, float timeSeconds) {
        if (animator == null || animator.getAnimationCount() <= index) return;

        animator.applyAnimation(index, Math.max(0f, timeSeconds));
        animator.updateBoneMatrices();
    }
}
