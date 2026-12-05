import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from retrieve import embeddinggemma
from retrieve_emb import run_worry_quote_full as judge
from retrieve_emb.build_embeddinggemma_index import build
from retrieve_emb.run_dataset_pipeline import run_dataset


def write(path, rows):
    path.write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')


def vectors(texts, *args, **kwargs):
    result = np.array([[1, 1 + len(t) % 3, 1 + len(t) % 5] for t in texts], dtype=np.float32)
    return result / np.linalg.norm(result, axis=1, keepdims=True)


@pytest.fixture
def inference(monkeypatch):
    calls = []
    monkeypatch.setattr(embeddinggemma, 'ollama_embed', vectors)
    monkeypatch.setattr(judge, 'embed_cases', vectors)
    monkeypatch.setattr(judge, 'create_text_generator', lambda *a, **k: object())
    def evaluate(generator, pair, **kwargs):
        calls.append(pair['pair_id'])
        return {'appropriate': pair['worry'] != 'reject'}, {'valid': True}
    monkeypatch.setattr(judge, 'judge_pair', evaluate)
    return calls


def test_multiple_files_new_cache_pause_resume_export(tmp_path, inference):
    a, b, q = tmp_path/'a.jsonl', tmp_path/'b.jsonl', tmp_path/'q.json'
    write(a, [{'sample_id': 'setA-w1', 'worry': 'worry A', 'summary': 'context A'}])
    write(b, [{'sample_id': 'setB-w1', 'worry': 'reject', 'summary': 'context B'}])
    q.write_text(json.dumps([
        {'quote_id': 'quote-alpha', 'quote': 'quote A', 'case': 'context A'},
        {'quote_id': 'quote-beta', 'quote': 'quote B', 'case': 'context B'},
    ]), encoding='utf-8')
    out = tmp_path/'run'
    prepared = run_dataset([a,b], [q], out, prepare_only=True)
    assert prepared['state'] == 'prepared' and not inference
    paused = run_dataset([a,b], [q], out, resume=True, max_pairs=1)
    assert paused['state'] == 'paused' and len(inference) == 1
    result = run_dataset([a,b], [q], out, resume=True)
    assert result['state'] == 'completed'
    assert (result['worries'],result['quotes'],result['approved_links']) == (1,2,2)
    assert len(inference) == 4 and len(set(inference)) == 4
    run_dataset([a,b], [q], out, resume=True)
    assert len(inference) == 4
    manifest = json.loads((out/'android_bundle/manifest.json').read_text())
    for name, digest in manifest['sha256'].items():
        assert hashlib.sha256((out/'android_bundle'/name).read_bytes()).hexdigest() == digest
    assert np.fromfile(out/'android_bundle/worry_embeddings.f32', dtype='<f4').size == 3
    # Same input filename but changed contents cannot reuse the old Judge or vectors.
    before = (out/'inputs/worries.jsonl').read_bytes()
    write(a, [{'sample_id':'setA-w1','worry':'changed','summary':'context A'}])
    with pytest.raises(ValueError, match='Dataset/config changed'):
        run_dataset([a,b], [q], out, resume=True)
    assert (out/'inputs/worries.jsonl').read_bytes() == before
    fresh = run_dataset([a,b], [q], tmp_path/'run-v2')
    assert fresh['state'] == 'completed'
    extra = tmp_path/'extra-quotes.jsonl'
    write(extra, [{'quote_id':'new-quote', 'quote':'new quote', 'case':'new context'}])
    with pytest.raises(ValueError, match='Dataset/config changed'):
        run_dataset([a,b], [q,extra], tmp_path/'run-v2', resume=True)
    expanded = run_dataset([a,b], [q,extra], tmp_path/'run-v3')
    assert (expanded['worries'], expanded['quotes'], expanded['approved_links']) == (1,3,3)


def test_invalid_data_fails_before_output(tmp_path):
    w,q = tmp_path/'w.jsonl', tmp_path/'q.jsonl'
    write(w,[{'sample_id':'x','worry':'raw only'}])
    write(q,[{'quote_id':'q','quote':'text','case':'case'}])
    with pytest.raises(ValueError, match='label extraction'):
        run_dataset([w],[q],tmp_path/'out',prepare_only=True)
    assert not (tmp_path/'out').exists()
    write(w,[{'sample_id':'x','worry':'text','summary':'case'}])
    with pytest.raises(ValueError, match='Duplicate'):
        run_dataset([w,w],[q],tmp_path/'out',prepare_only=True)


def test_index_rejects_changed_data_without_overwriting(tmp_path, inference):
    w,q,l = tmp_path/'w.jsonl',tmp_path/'q.jsonl',tmp_path/'links.jsonl'
    write(w,[{'sample_id':'w1','worry':'first','summary':'case'}])
    write(q,[{'quote_id':'q','quote':'quote','case':'case'}])
    write(l,[{'sample_id':'w1','safe_quote_ids':['q']}])
    out=tmp_path/'index'
    build(w,q,l,out,model='fake')
    before={p.name:p.read_bytes() for p in out.iterdir() if p.is_file()}
    write(w,[{'sample_id':'w2','worry':'first','summary':'case'}])
    write(l,[{'sample_id':'w2','safe_quote_ids':['q']}])
    with pytest.raises(ValueError,match='source data changed'):
        build(w,q,l,out,model='fake')
    assert before == {p.name:p.read_bytes() for p in out.iterdir() if p.is_file()}


def test_zero_approved_links_does_not_publish_index(tmp_path, inference):
    w,q=tmp_path/'w.jsonl',tmp_path/'q.jsonl'
    write(w,[{'sample_id':'w','worry':'reject','summary':'case'}])
    write(q,[{'quote_id':'q','quote':'quote','case':'case'}])
    with pytest.raises(ValueError,match='No Worries'):
        run_dataset([w],[q],tmp_path/'run')
    assert not (tmp_path/'run/android_bundle').exists()
