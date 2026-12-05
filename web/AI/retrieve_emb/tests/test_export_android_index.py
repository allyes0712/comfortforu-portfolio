import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from retrieve_emb.export_android_index import export_android_index


def write_jsonl(path, rows):
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )


def fixture_index(path):
    write_jsonl(path / "worries.jsonl", [{
        "sample_id": "w1",
        "worry": "시험이 걱정돼요",
        "summary": "시험 결과를 불안해한다.",
        "emotion_primary": "불안",
        "predicted_situation_primary": "실패/미달",
        "safe_quote_ids": ["q1"],
        "persona_summary": "Android 번들에는 포함되면 안 되는 큰 필드",
    }])
    write_jsonl(path / "quotes.jsonl", [{
        "quote_id": "q1",
        "quote": "다시 시작할 수 있다.",
        "case": "실패 후 다시 시작하기 어렵다.",
        "situation": ["실패/미달"],
        "behavior": "KEEP",
        "solution": "Hope Induction",
        "source_metadata": {"author": "작가", "search": "제외"},
    }])
    np.save(path / "worry_embeddings.npy", np.asarray([[0.6, 0.8]], dtype=np.float32))
    np.save(path / "quote_case_embeddings.npy", np.asarray([[1.0, 0.0]], dtype=np.float32))
    (path / "manifest.json").write_text(json.dumps({
        "version": "test",
        "model": "embeddinggemma:test",
        "embedding_dimension": 2,
        "query_prefix": "query: ",
        "document_prefix": "document: ",
    }), encoding="utf-8")


def test_export_writes_slim_id_addressable_android_bundle(tmp_path):
    source, output = tmp_path / "source", tmp_path / "output"
    source.mkdir()
    fixture_index(source)

    manifest = export_android_index(source, output)

    worry = json.loads((output / "worries.jsonl").read_text(encoding="utf-8"))
    quote = json.loads((output / "quotes.jsonl").read_text(encoding="utf-8"))
    assert worry["id"] == "w1" and worry["embedding_row"] == 0
    assert worry["safe_quote_ids"] == ["q1"]
    assert "persona_summary" not in worry
    assert quote["id"] == "q1" and quote["embedding_row"] == 0
    assert json.loads((output / "worry_ids.json").read_text(encoding="utf-8"))["row_to_id"] == ["w1"]
    assert np.fromfile(output / "worry_embeddings.f32", dtype="<f4").tolist() == pytest.approx([0.6, 0.8])
    assert manifest["target_runtime_compatibility"] == "unverified"
    assert manifest["approved_link_count"] == 1


def test_export_rejects_unknown_safe_quote(tmp_path):
    source, output = tmp_path / "source", tmp_path / "output"
    source.mkdir()
    fixture_index(source)
    worries = [json.loads((source / "worries.jsonl").read_text(encoding="utf-8"))]
    worries[0]["safe_quote_ids"] = ["missing"]
    write_jsonl(source / "worries.jsonl", worries)

    with pytest.raises(ValueError, match="unknown Quotes"):
        export_android_index(source, output)


def test_export_marks_exact_model_artifact_as_runtime_unverified(tmp_path):
    source, output = tmp_path / "source", tmp_path / "output"
    source.mkdir()
    fixture_index(source)
    manifest_path = source / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["model_artifact"] = {
        "name": "android.gguf", "sha256": "abc", "size": 123,
        "path": "ignored-local-path",
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = export_android_index(source, output)

    assert result["target_runtime_compatibility"] == "model-aligned-runtime-unverified"
    assert result["model_artifact"] == {
        "name": "android.gguf", "sha256": "abc", "size": 123,
    }
