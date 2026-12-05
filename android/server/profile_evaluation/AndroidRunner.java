import dalvik.system.PathClassLoader;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;

// 합성 입력을 표준 입력에서 받아 설치된 디버그 앱의 JNI 엔진으로 실행한다.
// 앱의 편지 데이터나 서버 프로필을 읽거나 갱신하지 않는다.
public class AndroidRunner {
    public static void main(String[] args) throws Exception {
        String apk = args[0], model = args[1];
        boolean generate = args[2].equals("generate");
        PathClassLoader loader = new PathClassLoader(apk, apk + "!/lib/arm64-v8a", AndroidRunner.class.getClassLoader());
        Class<?> api = Class.forName("com.comfortforu.data.llama.LlamaNative", true, loader);
        Object engine = api.getField("INSTANCE").get(null);
        api.getMethod("init").invoke(engine);
        long handle = (Long) (generate
            ? api.getMethod("loadGenerationModel", String.class, int.class).invoke(engine, model, 2048)
            : api.getMethod("loadEmbeddingModel", String.class).invoke(engine, model));
        if (handle == 0) throw new IllegalStateException("Model load failed");
        Method run = generate ? api.getMethod("generate", long.class, String.class, int.class)
                              : api.getMethod("embed", long.class, String.class);
        try (BufferedReader input = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8))) {
            String line;
            while ((line = input.readLine()) != null) {
                JSONObject job = new JSONObject(line);
                String text = job.getString("text");
                Object output = generate ? run.invoke(engine, handle, text, 256)
                                         : new JSONArray((float[]) run.invoke(engine, handle, text));
                System.out.println(new JSONObject().put("id", job.getString("id")).put("output", output));
            }
        } finally {
            api.getMethod(generate ? "freeGenerationModel" : "freeEmbeddingModel", long.class).invoke(engine, handle);
        }
    }
}
