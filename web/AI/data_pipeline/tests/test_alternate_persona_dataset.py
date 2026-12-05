import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from worry_generation import persona_situation_panel as panel
from label_extraction import run_worry_labeling as labeling


@pytest.mark.parametrize('extension', ['csv', 'json', 'jsonl'])
def test_alternate_personas_generation_labeling_and_resume(tmp_path, monkeypatch, extension):
    source=tmp_path/f'personas.{extension}'
    mapping=tmp_path/'mapping.json'
    mapping.write_text(json.dumps({'persona_id':'uid','persona_summary':'bio'}),encoding='utf-8')
    rows=[{'uid':'external-A','bio':'A person'}, {'uid':'external-B','bio':'Another person'}]
    if extension=='csv':
        source.write_text('uid,bio\nexternal-A,A person\nexternal-B,Another person\n',encoding='utf-8-sig')
    elif extension=='json':
        source.write_text(json.dumps(rows),encoding='utf-8-sig')
    else:
        source.write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8-sig')
    output=tmp_path/'generated'
    args=['generate','--input',str(source),'--column-map',str(mapping),'--num-personas','2',
          '--id-prefix','external-','--output-dir',str(output)]
    monkeypatch.setattr(sys,'argv',args+['--prepare-only'])
    assert panel.main()==0
    monkeypatch.setattr(panel,'create_text_generator',lambda *a,**k: object())
    monkeypatch.setattr(panel,'generate_worry',lambda gen,assignment,**kw:
                        ('worry '+assignment['sample_id'],{'valid':True,'attempts':1}))
    monkeypatch.setattr(panel,'judge_quality',lambda *a,**kw: ({'accepted':True},{'valid':True}))
    monkeypatch.setattr(sys,'argv',args+['--resume'])
    assert panel.main()==0
    generated=panel.read_jsonl(output/'generated_worries.jsonl')
    assert len(generated)==26 and all(r['sample_id'].startswith('external-') for r in generated)
    assert panel.main()==0
    assert len(panel.read_jsonl(output/'generated_worries.jsonl'))==26
    monkeypatch.setattr(labeling,'extract_worry_labels',lambda *a,**kw: ({
        'summary':'A situation', 'emotion':{'primary':'불안','secondary':None},
        'situation':{'primary':'실패/미달','secondary':None}}, {'valid':True,'attempts':1}))
    labeled=tmp_path/'labeled'
    kwargs=dict(label_model='fake',max_retries=1,max_samples=None)
    assert labeling.run_labeling(output,labeled,object(),resume=False,**kwargs)==0
    assert labeling.run_labeling(output,labeled,object(),resume=True,**kwargs)==0
    assert len(panel.read_jsonl(labeled/'all_results.jsonl'))==26
    assignments=panel.read_jsonl(output/'personas.jsonl')
    split=panel.split_personas([r['persona_id'] for r in assignments],3407)
    assert not set(split['train']) & set(split['test'])
    # Same ID with different text must not inherit the previous label result.
    generated[0]['worry']='changed worry'
    panel.atomic_write_jsonl(output/'generated_worries.jsonl',generated)
    with pytest.raises(ValueError,match='source data changed'):
        labeling.run_labeling(output,labeled,object(),resume=True,**kwargs)
    source.write_text(source.read_text(encoding='utf-8-sig').replace('A person','Changed person'),encoding='utf-8')
    with pytest.raises(ValueError,match='Resume configuration mismatch'):
        panel.main()


def test_validates_every_persona_row_and_empty_summary(tmp_path):
    source=tmp_path/'bad.json'
    source.write_text(json.dumps([{'persona_id':'a','persona_summary':'ok'}, {'persona_id':'b'}]))
    with pytest.raises(ValueError,match='row 2'):
        panel.load_persona_source(source)
