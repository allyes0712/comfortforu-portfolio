package com.example.chatagent.platform.rendering3d.engine;

import android.content.Context;
import android.util.Log;

import com.google.android.filament.Engine;
import com.google.android.filament.EntityManager;
import com.google.android.filament.Scene;
import com.google.android.filament.gltfio.AssetLoader;
import com.google.android.filament.gltfio.FilamentAsset;
import com.google.android.filament.gltfio.ResourceLoader;
import com.google.android.filament.gltfio.UbershaderProvider;

import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;

public class GlbModelLoader {
    private final Engine engine;
    private final Scene scene;

    private final UbershaderProvider materials;
    private final AssetLoader assetLoader;
    private final ResourceLoader resourceLoader;
    private final java.util.Set<GlbModel> loadedModels = java.util.Collections.newSetFromMap(new java.util.concurrent.ConcurrentHashMap<>());
    private final java.util.Set<InstancedGlbModel> loadedInstancedModels = java.util.Collections.newSetFromMap(new java.util.concurrent.ConcurrentHashMap<>());

    public GlbModelLoader(Engine engine, Scene scene) {
        this.engine = engine;
        this.scene = scene;

        this.materials = new UbershaderProvider(engine);
        this.assetLoader = new AssetLoader(
                engine,
                materials,
                EntityManager.get()
        );

        this.resourceLoader = new ResourceLoader(engine);
    }

    public GlbModel load(Context context, String assetPath) {
        try {
            try (java.io.DataInputStream input = new java.io.DataInputStream(context.getAssets().open(assetPath))) {
                byte[] bytes = new byte[input.available()];
                input.readFully(bytes);
                return loadFromBytes(bytes);
            }

        } catch (IOException e) {
            throw new RuntimeException("Failed to load GLB: " + assetPath, e);
        }
    }

    public GlbModel loadFromBytes(byte[] bytes) {
        ByteBuffer buffer = ByteBuffer.allocateDirect(bytes.length);
        buffer.put(bytes);
        buffer.flip();

        FilamentAsset asset = assetLoader.createAsset(buffer);

        if (asset == null) {
            throw new IllegalStateException("Failed to create procedural asset");
        }

        resourceLoader.loadResources(asset);
        asset.releaseSourceData();

        scene.addEntities(asset.getEntities());

        GlbModel model = new GlbModel(engine, asset);
        loadedModels.add(model);
        return model;
    }

    public static class InstancedGlbModel {
        private final FilamentAsset asset;
        private final java.util.List<com.google.android.filament.gltfio.FilamentInstance> instances;

        public InstancedGlbModel(FilamentAsset asset, java.util.List<com.google.android.filament.gltfio.FilamentInstance> instances) {
            this.asset = asset;
            this.instances = instances;
        }

        public FilamentAsset getAsset() {
            return asset;
        }

        public java.util.List<com.google.android.filament.gltfio.FilamentInstance> getInstances() {
            return instances;
        }
    }

    public InstancedGlbModel loadInstanced(Context context, String assetPath, int count) {
        try {
            InputStream inputStream = context.getAssets().open(assetPath);
            byte[] bytes = new byte[inputStream.available()];
            int read = inputStream.read(bytes);
            inputStream.close();

            return loadInstancedFromBytes(bytes, count);
        } catch (IOException e) {
            Log.e("Filament", "Error reading instanced GLB: " + assetPath, e);
            return new InstancedGlbModel(null, java.util.Collections.emptyList());
        }
    }

    /**
     * Shares geometry, textures and materials while creating each animated node
     * hierarchy separately. Some node-animated GLBs flicker when all instances
     * are created through createInstancedAsset in one native call.
     */
    public InstancedGlbModel loadSharedResourceInstances(
            Context context,
            String assetPath,
            int count
    ) {
        if (count <= 0) {
            return new InstancedGlbModel(null, java.util.Collections.emptyList());
        }
        try {
            InputStream inputStream = context.getAssets().open(assetPath);
            byte[] bytes = new byte[inputStream.available()];
            inputStream.read(bytes);
            inputStream.close();

            ByteBuffer buffer = ByteBuffer.allocateDirect(bytes.length);
            buffer.put(bytes);
            buffer.flip();

            FilamentAsset asset = assetLoader.createAsset(buffer);
            if (asset == null || asset.getInstance() == null) {
                Log.e("Filament", "Failed to create shared-resource asset: " + assetPath);
                return new InstancedGlbModel(null, java.util.Collections.emptyList());
            }

            java.util.List<com.google.android.filament.gltfio.FilamentInstance> instances =
                    new java.util.ArrayList<>(count);
            instances.add(asset.getInstance());
            for (int index = 1; index < count; index++) {
                com.google.android.filament.gltfio.FilamentInstance instance =
                        assetLoader.createInstance(asset);
                if (instance != null) {
                    instances.add(instance);
                }
            }

            resourceLoader.loadResources(asset);
            asset.releaseSourceData();
            for (com.google.android.filament.gltfio.FilamentInstance instance : instances) {
                scene.addEntities(instance.getEntities());
            }

            InstancedGlbModel model = new InstancedGlbModel(asset, instances);
            loadedInstancedModels.add(model);
            return model;
        } catch (IOException e) {
            Log.e("Filament", "Error reading shared-resource GLB: " + assetPath, e);
            return new InstancedGlbModel(null, java.util.Collections.emptyList());
        }
    }

    public InstancedGlbModel loadInstancedFromBytes(byte[] bytes, int count) {
        if (count <= 0) return new InstancedGlbModel(null, java.util.Collections.emptyList());

        ByteBuffer buffer = ByteBuffer.allocateDirect(bytes.length);
        buffer.put(bytes);
        buffer.flip();

        int secondaryCount = Math.max(0, count - 1);
        com.google.android.filament.gltfio.FilamentInstance[] secondaries =
                new com.google.android.filament.gltfio.FilamentInstance[secondaryCount];

        FilamentAsset asset = assetLoader.createInstancedAsset(buffer, secondaries);
        if (asset == null) {
            Log.e("Filament", "Failed to create instanced asset from bytes");
            return new InstancedGlbModel(null, java.util.Collections.emptyList());
        }

        resourceLoader.loadResources(asset);
        asset.releaseSourceData();

        java.util.List<com.google.android.filament.gltfio.FilamentInstance> allInstances = new java.util.ArrayList<>(count);
        if (asset.getInstance() != null) {
            allInstances.add(asset.getInstance());
            scene.addEntities(asset.getInstance().getEntities());
        }
        for (com.google.android.filament.gltfio.FilamentInstance sec : secondaries) {
            if (sec != null) {
                allInstances.add(sec);
                scene.addEntities(sec.getEntities());
            }
        }

        InstancedGlbModel instancedModel = new InstancedGlbModel(asset, allInstances);
        loadedInstancedModels.add(instancedModel);
        return instancedModel;
    }

    public void destroyInstanced(InstancedGlbModel instancedModel) {
        if (instancedModel == null || instancedModel.getAsset() == null) return;
        loadedInstancedModels.remove(instancedModel);
        FilamentAsset asset = instancedModel.getAsset();
        for (com.google.android.filament.gltfio.FilamentInstance inst : instancedModel.getInstances()) {
            if (inst != null) {
                scene.removeEntities(inst.getEntities());
            }
        }
        scene.removeEntities(asset.getEntities());
        assetLoader.destroyAsset(asset);
    }

    public void setInstanceTransform(com.google.android.filament.gltfio.FilamentInstance instance, float[] matrix) {
        if (instance == null) return;
        int root = instance.getRoot();
        com.google.android.filament.TransformManager tm = engine.getTransformManager();
        int inst = tm.getInstance(root);
        if (inst != 0) {
            tm.setTransform(inst, matrix);
        }
    }

    public void enableInstanceShadows(com.google.android.filament.gltfio.FilamentInstance instance) {
        if (instance == null) return;
        com.google.android.filament.RenderableManager rm = engine.getRenderableManager();
        for (int entity : instance.getEntities()) {
            if (rm.hasComponent(entity)) {
                int inst = rm.getInstance(entity);
                rm.setCastShadows(inst, true);
                rm.setReceiveShadows(inst, true);
            }
        }
    }

    public Engine getEngine() {
        return engine;
    }

    public Scene getScene() {
        return scene;
    }

    public AssetLoader getAssetLoader() {
        return assetLoader;
    }

    public void destroy(GlbModel model) {
        if (model != null && model.getAsset() != null) {
            loadedModels.remove(model);
            scene.removeEntities(model.getAsset().getEntities());
            assetLoader.destroyAsset(model.getAsset());
        }
    }

    public void release() {
        for (GlbModel model : new java.util.ArrayList<>(loadedModels)) {
            destroy(model);
        }
        loadedModels.clear();

        for (InstancedGlbModel instanced : new java.util.ArrayList<>(loadedInstancedModels)) {
            destroyInstanced(instanced);
        }
        loadedInstancedModels.clear();

        resourceLoader.destroy();
        assetLoader.destroy();
        // The coast is recreated on tab changes, so release the native material provider too.
        materials.destroyMaterials();
        materials.destroy();
    }
}
