package com.comfortforu.data.retrieval

import java.io.File
import java.io.InputStream
import java.io.SequenceInputStream
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class RetrievalAssetsTest {
    @get:Rule val temporaryFolder = TemporaryFolder()

    private fun assets(open: (File) -> InputStream = File::inputStream): RetrievalAssets =
        RetrievalAssets { path -> open(File("src/main/assets", path)) }

    @Test fun catalogReadsOnlyManifestAndQuoteRecords() {
        val opened = mutableListOf<File>()
        val assets = assets { file ->
            opened += file
            file.inputStream()
        }
        val quotes = QuoteCatalogLoader(assets).load()

        assertTrue(quotes.isNotEmpty())
        assertEquals(quotes.size, assets.quoteCount)
        assertEquals(listOf("json", "jsonl"), opened.map { it.extension })
    }

    @Test fun catalogAndTasteRejectUnsupportedFormatBeforeOpeningDataFiles() {
        val assets = RetrievalAssets { path ->
            assertTrue(path.endsWith("/manifest.json"))
            """{"format":"unsupported"}""".byteInputStream()
        }
        assertThrows(IllegalArgumentException::class.java) { QuoteCatalogLoader(assets).load() }
        assertThrows(IllegalArgumentException::class.java) {
            TasteRecommenderLoader(assets).load(emptyList()) { error("모델 실행 전 검증") }
        }
    }

    @Test fun rejectsChangedQuoteFileEvenIfItStillParses() {
        val assets = assets { file ->
            // JSONL 끝의 줄바꿈은 파싱 결과가 같아도 번들 해시를 바꾼다.
            if (file.extension == "jsonl") SequenceInputStream(file.inputStream(), "\n".byteInputStream())
            else file.inputStream()
        }
        assertThrows(IllegalArgumentException::class.java) { QuoteCatalogLoader(assets).load() }
    }

    @Test fun bothRecommendersLoadTheBundledCorpusUsingEmbeddingRows() {
        val assets = assets()
        val quotes = QuoteCatalogLoader(assets).load().reversed()
        val taste = TasteRecommenderLoader(assets).load(quotes) { error("첫 추천에는 모델이 필요하지 않다") }
        assertTrue(taste.recommend(emptyList()).picks.isNotEmpty())

        val bundle = BundleLoader(assets).load()
        val query = assets.quoteCaseMatrix(quotes).vector(quotes.first().row)
        val selected = bundle.recommender.recommend(query, query)
        assertTrue(selected.isNotEmpty())
        assertTrue(selected.all { it.quote in quotes })
    }

    @Test fun verifiesTheModelAgainstTheManifestDigest() {
        // SHA-256 표준 예제인 "abc"로 일치하는 모델과 바뀐 모델을 같은 manifest에 대조한다.
        val digest = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        val assets = RetrievalAssets { """{"format":"comfortforu.android.retrieval.v1","model_artifact":{"sha256":"$digest"}}""".byteInputStream() }
        val file = temporaryFolder.newFile()
        file.writeText("abc")
        assets.verifyEmbeddingModel(file)

        file.writeText("abd")
        assertThrows(IllegalStateException::class.java) { assets.verifyEmbeddingModel(file) }
    }

    @Test fun rejectsMismatchedQuoteIdBeforeUsingItsVector() {
        val assets = assets()
        val quotes = QuoteCatalogLoader(assets).load().toMutableList()
        quotes[0] = quotes.first().copy(id = quotes.last().id)
        assertThrows(IllegalArgumentException::class.java) { assets.quoteCaseMatrix(quotes) }
    }
}
