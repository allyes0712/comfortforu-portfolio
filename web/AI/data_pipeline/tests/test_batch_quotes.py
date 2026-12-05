import importlib.util
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

PATH = Path(__file__).resolve().parents[1] / "label_extraction/tools/batch_quotes.py"
SPEC = importlib.util.spec_from_file_location("batch_quotes_test_module", PATH)
batch = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(batch)


def test_resume_retries_only_failed_flow_and_preserves_quote_id(tmp_path):
    source, output = tmp_path / "input.json", tmp_path / "run"
    source.write_text(json.dumps([{"quote_id": "0", "quote": "test quote"}]), encoding="utf-8")
    argv = [str(PATH), "--input", str(source), "--output-dir", str(output)]
    labels = ({"case": "label case", "situation": ["family", "work"]}, {"valid": True})
    with patch.object(sys, "argv", argv), patch.object(batch, "OllamaTextGenerator"), \
         patch.object(batch, "extract_quote_case_situation", return_value=labels), \
         patch.object(batch, "extract_quote_embedding_profile", return_value=(None, {"valid": False})):
        assert batch.main() == 2
    profile = ({"case": "profile case", "behavior": "KEEP", "solution": "Motivation"}, {"valid": True})
    with patch.object(sys, "argv", argv + ["--resume"]), patch.object(batch, "OllamaTextGenerator"), \
         patch.object(batch, "extract_quote_case_situation") as call_labels, \
         patch.object(batch, "extract_quote_embedding_profile", return_value=profile) as call_profile:
        assert batch.main() == 0
        call_labels.assert_not_called()
        call_profile.assert_called_once()
    result = json.loads((output / "labeled_quotes.jsonl").read_text(encoding="utf-8"))
    assert result["quote_id"] == "0"
    assert result["case"] == "profile case"
    assert result["label_case"] == "label case"
    assert (output / "failures.jsonl").read_text(encoding="utf-8") == ""
    with patch.object(sys, "argv", argv + ["--resume"]), patch.object(batch, "OllamaTextGenerator"), \
         patch.object(batch, "extract_quote_case_situation") as call_labels, \
         patch.object(batch, "extract_quote_embedding_profile") as call_profile:
        assert batch.main() == 0
        call_labels.assert_not_called()
        call_profile.assert_not_called()


def test_resume_rejects_changed_prompt_version(tmp_path):
    source, output = tmp_path / "input.json", tmp_path / "run"
    source.write_text('[{"quote_id":"0","quote":"test"}]', encoding="utf-8")
    argv = [str(PATH), "--input", str(source), "--output-dir", str(output), "--prepare-only"]
    with patch.object(sys, "argv", argv):
        assert batch.main() == 0
    with patch.object(sys, "argv", argv + ["--resume"]), patch.object(batch, "QUOTE_PROMPT_VERSION", "changed"):
        with pytest.raises(ValueError, match="Resume"):
            batch.main()
