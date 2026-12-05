package com.comfortforu.app

import android.content.Context
import com.comfortforu.domain.retrieval.QueryLabels
import android.net.Uri
import com.comfortforu.data.analysis.LlmResponseParser
import com.comfortforu.data.analysis.LlmWorryAnalyzer
import com.comfortforu.data.analysis.MetaLabels
import com.comfortforu.data.embedding.WorryEmbeddingStore
import com.comfortforu.data.llama.EmbeddingCache
import com.comfortforu.data.llama.LlamaEmbeddingEngine
import com.comfortforu.data.llama.LlamaLlmEngine
import com.comfortforu.data.llama.ModelFileManager
import com.comfortforu.data.loader.JsonLoader
import com.comfortforu.data.repository.JsonWorryRepository
import com.comfortforu.domain.embedding.EmbeddingSimilarityScorer
import com.comfortforu.domain.labelScoring.LabelSimilarityScorer
import com.comfortforu.domain.model.search.WorrySearchResult
import com.comfortforu.domain.search.DefaultWorryReranker
import com.comfortforu.domain.search.DefaultWorryRetriever
import com.comfortforu.domain.usecase.SearchWorriesUseCase
import com.comfortforu.domain.usecase.RecommendQuotesUseCase
import com.comfortforu.domain.usecase.QuoteRecommendationResult
import com.comfortforu.data.retrieval.BundleLoader
import com.comfortforu.data.retrieval.LlmQuoteComfortSelector
import com.comfortforu.data.retrieval.RetrievalAssets
import com.comfortforu.domain.llm.LlmEngine
import com.comfortforu.data.history.WorryHistoryStore
import com.comfortforu.data.notebook.NotebookRepository
import com.comfortforu.data.retrieval.QuoteCatalogLoader
import com.comfortforu.data.retrieval.TasteRecommenderLoader
import com.comfortforu.domain.usecase.GenerateLetterReplyUseCase
import com.comfortforu.domain.usecase.RecommendationAnalysis
import java.io.File
import com.comfortforu.domain.retrieval.unitVector

class AppContainer(context: Context) : AutoCloseable {
    private companion object {
        const val EMBEDDING_MODEL = "embeddinggemma-300m-Q4_0.gguf"
        const val ANALYSIS_MODEL = "Qwen3-1.7B-Q8_0.gguf"
        const val RECOMMENDATION_MODEL = "imported-recommendation"
    }

    private val appContext = context.applicationContext
    private var closed = false

    // 화면과 답장 생성이 한 저장소 인스턴스를 공유해야 기록 갱신과 관찰이 같은 잠금을 사용한다.
    internal val historyStore = WorryHistoryStore(File(appContext.filesDir, "worry-history.json"))
    internal val notebook = NotebookRepository(
        directory = appContext.filesDir,
        loadQuotes = QuoteCatalogLoader(appContext)::load,
        loadTasteEngine = { TasteRecommenderLoader(appContext).load(it, ::embedPreferenceWorry) },
        modelKey = ::categoryModelKey,
        generateName = ::nameNotebookCategory,
    )
    internal val generateLetterReply = GenerateLetterReplyUseCase({ entry, onAnalyzed ->
        val summary = entry.summary
        if (entry.photoProfile != null && !summary.isNullOrBlank() && entry.summaryVector.isNotEmpty()) {
            val labels = QueryLabels(entry.situations, entry.emotions, entry.behaviors, entry.solution)
            recommendQuotesUseCase.recommendAnalyzed(entry.input, RecommendationAnalysis(summary, labels, entry.summaryVector), onAnalyzed)
        } else recommendQuotes(entry.input, onAnalyzed)
    }, historyStore::update)

    // 추천과 취향 임베딩은 같은 번들과 모델을 사용하므로 검증에 성공한 뒤에는 해시를 다시 계산하지 않는다.
    private val verifiedEmbeddingAssets by lazy {
        RetrievalAssets(appContext).apply { verifyEmbeddingModel(embeddingModelFile) }
    }

    private val recommendQuotesUseCase by lazy {
        val availableModels = appContext.assets.list("models").orEmpty().toSet()
        check(EMBEDDING_MODEL in availableModels) { "추천에 필요한 모델이 없습니다: $EMBEDDING_MODEL" }
        check(ModelFileManager.isRecommendationModelReady(appContext)) { "추천용 GGUF 모델을 먼저 불러와 주세요." }
        val bundle = BundleLoader(verifiedEmbeddingAssets).load()
        RecommendQuotesUseCase(bundle.recommender, embeddingCache, worryAnalyzer,
            bundle.queryPrefix, bundle.dimension, LlmQuoteComfortSelector(object : LlmEngine {
                override fun generate(prompt: String) = generateWithModel(RECOMMENDATION_MODEL, prompt)
            }))
    }

    // Installations without bundled Qwen use the already verified, imported generation model.
    private val analysisModel by lazy {
        if (ANALYSIS_MODEL in appContext.assets.list("models").orEmpty()) ANALYSIS_MODEL else RECOMMENDATION_MODEL
    }

    private val embeddingModelFile by lazy {
        ModelFileManager.copyModelToInternal(
            appContext,
            EMBEDDING_MODEL
        )
    }

    private val embeddingEngineDelegate = lazy {
        LlamaEmbeddingEngine(embeddingModelFile)
    }
    private val embeddingEngine by embeddingEngineDelegate

    /** Original worry as a document, in the same embedding space as bundled CASE documents. */
    @Synchronized
    fun embedPreferenceWorry(text: String): FloatArray {
        check(!closed) { "AppContainer is closed" }
        require(text.isNotBlank())
        val assets = verifiedEmbeddingAssets
        val vector = embeddingCache.embed(assets.documentPrefix + text.trim())
        require(vector.size == assets.dimension)
        return unitVector(vector)
    }

    private var activeLlmEngine: LlamaLlmEngine? = null
    private var activeLlmModel: String? = null

    // Requests and close() share the container lock. Only one generation model stays loaded.
    @Synchronized
    private fun generateWithModel(modelName: String, prompt: String): String {
        return engineFor(modelName).generate(prompt)
    }

    private fun engineFor(modelName: String): LlamaLlmEngine {
        check(!closed) { "AppContainer is closed" }
        if (activeLlmModel != modelName) {
            activeLlmEngine?.close()
            activeLlmEngine = null
            activeLlmModel = null
            val isRecommendation = modelName == RECOMMENDATION_MODEL
            val file = if (isRecommendation) {
                checkNotNull(ModelFileManager.recommendationModel(appContext)) {
                    "추천용 GGUF 모델을 먼저 불러와 주세요."
                }.file
            } else ModelFileManager.copyModelToInternal(appContext, modelName)
            activeLlmEngine = LlamaLlmEngine(file.absolutePath,
                contextSize = if (isRecommendation) 4096 else 2048,
                maxTokens = if (isRecommendation) 512 else 256)
            activeLlmModel = modelName
        }
        return checkNotNull(activeLlmEngine)
    }

    @Synchronized
    fun analyzeLetter(letter: String): RecommendationAnalysis = recommendQuotesUseCase.analyze(letter)

    @Synchronized
    fun interpretPhoto(letter: String, jpeg: ByteArray, analysis: RecommendationAnalysis): String {
        val projector = checkNotNull(ModelFileManager.projector(appContext)) { "설정에서 mmproj를 가져와 주세요." }
        val engine = engineFor(RECOMMENDATION_MODEL)
        engine.loadProjector(projector.file.absolutePath)
        // 편지에서 확인되는 감정과 보이는 장면을 먼저 구분한 뒤 근거가 있는 관계만 초안에 담는다.
        return engine.generateImage("""
            한국어로 편지 작성자에게 보여줄 짧은 기록을 작성하세요.
            사진에서 직접 보이는 장면을 먼저 한 문장으로 설명하세요.
            아래 라벨은 편지 원문에서 이미 추출했습니다. 감정을 다시 분류하지 마세요.
            원문에서 사진 속 장면과 라벨을 연결하는 표현을 인용하고, 그 근거로 이번 상황을 한 문장으로 정리하세요.
            연결 근거가 없으면 '편지와 사진의 관계는 확인하기 어려워요.'라고 쓰고 상황 추측은 생략하세요.
            인물의 표정에서 감정이나 성격을 추측하지 마세요.
            본문 요약: ${analysis.summary}
            감정 라벨: ${analysis.labels.emotions.joinToString().ifBlank { "없음" }}
            상황 라벨: ${analysis.labels.situations.joinToString().ifBlank { "없음" }}
            편지 본문:
            $letter
        """.trimIndent(), jpeg)
    }

    @Synchronized
    fun importProjector(uri: Uri): String {
        // 교체 검증 중 기존 인코더와 새 인코더가 동시에 메모리를 점유하지 않게 한다.
        activeLlmEngine?.close()
        activeLlmEngine = null
        activeLlmModel = null
        val engine = engineFor(RECOMMENDATION_MODEL)
        // 임시 경로로 검증한 인코더는 해제하고, 사용 시 확정된 파일 경로에서 연다.
        return try {
            ModelFileManager.importRecommendationModel(appContext, uri, projector = true) {
                engine.loadProjector(it.absolutePath)
            }.displayName
        } finally {
            engine.close()
            activeLlmEngine = null
            activeLlmModel = null
        }
    }

    @Synchronized
    fun importRecommendationModel(uri: Uri): String {
        check(!closed) { "AppContainer is closed" }
        activeLlmEngine?.close()
        activeLlmEngine = null
        activeLlmModel = null
        return ModelFileManager.importRecommendationModel(appContext, uri) { file ->
            // Load before committing so an incompatible model cannot replace the working selection.
            LlamaLlmEngine(file.absolutePath, contextSize = 4096, maxTokens = 512).use { }
        }.displayName
    }

    private val embeddingCacheDelegate = lazy {
        EmbeddingCache(embeddingEngine)
    }
    private val embeddingCache by embeddingCacheDelegate

    private val worryRepository by lazy {
        JsonWorryRepository(JsonLoader(appContext))
    }

    private val worryEmbeddingStore by lazy {
        WorryEmbeddingStore(worryRepository, embeddingCache)
    }

    private val worryAnalyzer by lazy {
        LlmWorryAnalyzer(
            engine = object : LlmEngine {
                override fun generate(prompt: String) = generateWithModel(analysisModel, prompt)
            },
            parser = LlmResponseParser(),
            labels = MetaLabels
        )
    }

    private val searchWorriesUseCase by lazy {
        val embeddingScorer = EmbeddingSimilarityScorer()
        SearchWorriesUseCase(
            analyzer = worryAnalyzer,
            retriever = DefaultWorryRetriever(embeddingCache, embeddingScorer),
            reranker = DefaultWorryReranker(LabelSimilarityScorer())
        )
    }

    @Synchronized
    fun searchWorries(input: String): WorrySearchResult {
        check(!closed) { "AppContainer is closed" }
        // 빈 검색에는 추론 모델이나 전체 고민 벡터를 준비하지 않는다.
        require(input.isNotBlank()) { "고민을 입력해 주세요." }
        return searchWorriesUseCase.search(input, worryEmbeddingStore.getAll())
    }

    @Synchronized
    fun categoryModelKey(): String {
        check(!closed) { "AppContainer is closed" }
        val file = ModelFileManager.recommendationModel(appContext)?.file ?: return ""
        return "${file.name}:${file.length()}:${file.lastModified()}"
    }

    @Synchronized
    fun nameNotebookCategory(category: com.comfortforu.domain.retrieval.NotebookCategory): String =
        com.comfortforu.data.notebook.CategoryNamePrompt.parse(generateWithModel(RECOMMENDATION_MODEL,
            com.comfortforu.data.notebook.CategoryNamePrompt.build(category)))

    @Synchronized
    fun recommendQuotes(input: String, onAnalyzed: (RecommendationAnalysis) -> Unit = {}): QuoteRecommendationResult {
        check(!closed) { "AppContainer is closed" }
        require(input.isNotBlank()) { "고민을 입력해 주세요." }
        return recommendQuotesUseCase.recommend(input, onAnalyzed)
    }

    @Synchronized
    override fun close() {
        if (closed) return
        closed = true
        activeLlmEngine?.close()
        activeLlmEngine = null
        activeLlmModel = null
        if (embeddingEngineDelegate.isInitialized()) {
            if (embeddingCacheDelegate.isInitialized()) embeddingCache.clear()
            embeddingEngine.close()
        }
    }
}
