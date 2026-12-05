package com.example.chatagent.platform.rendering3d.engine;

import android.content.Context;

public interface Scene3D {
    void setup(Context context, FilamentContext ctx);
    void update(float deltaSeconds);
    void release();
    void onResize(int width, int height);

    default void onTouchDown(float screenX, float screenY) {}
    default void onTouchMove(float screenX, float screenY, float deltaX, float deltaY) {}
    default void onTouchUp(float screenX, float screenY, float velocityX, float velocityY) {}
    default void onTap(float screenX, float screenY) {}
    default void onLongPress(float screenX, float screenY) {}
}
