"""Continue blind top-five review with the next ten preselected worries."""
import json
from pathlib import Path
from render_blind_review import PAGE

ROOT=Path(__file__).resolve().parent


def replace_once(text,old,new):
    assert text.count(old)==1,old
    return text.replace(old,new,1)


def main():
    data=json.loads((ROOT/'results/blind_top5_review_20261003/review_manifest.json').read_text(encoding='utf-8'))
    review=json.loads((ROOT/'blind_top5_human_review.json').read_text(encoding='utf-8'))
    assert review['fingerprint']==data['fingerprint']
    lookup={r['sample_id']:{q['quote_id'] for q in r['quotes']} for r in data['rows']}
    for r in review['records']:
        assert r['quote_id'] in lookup[r['sample_id']]
    data['initial_review']=review
    initial_ids={r['sample_id'] for r in data['rows'][:20]}
    next_ids={r['sample_id'] for r in data['rows'][20:30]}
    assert not initial_ids&next_ids
    assert not next_ids&{r['sample_id'] for r in review['records']}
    page=replace_once(PAGE,'<option value="initial">첫 검토 20개 고민</option><option value="all">전체 97개 고민</option>',
        '<option value="next10">추가 검토 10개 고민</option><option value="combined">누적 30개 고민</option><option value="initial">기존 20개 고민</option><option value="all">전체 97개 고민</option>')
    page=replace_once(page,'let records={},revealed=false,revealedAt=null;',
        "let records=Object.fromEntries(D.initial_review.records.map(r=>[r.sample_id+'::'+r.quote_id,r])),revealed=false,revealedAt=D.initial_review.revealed_at||null;")
    page=replace_once(page,"records=saved.records||{};revealedAt=saved.revealedAt||null;",
        "records={...records,...(saved.records||{})};revealedAt=saved.revealedAt||revealedAt;")
    page=replace_once(page,"function scope(){return $('#scope').value==='all'?D.rows:D.rows.slice(0,D.initial_count)}",
        "function scope(){const s=$('#scope').value;return s==='all'?D.rows:s==='next10'?D.rows.slice(20,30):s==='combined'?D.rows.slice(0,30):D.rows.slice(0,20)}")
    page=replace_once(page,'function updateStatus(){',
        "function updateStatus(){$('#reveal').disabled=!D.rows.slice(20,30).every(done);")
    page=replace_once(page,"$('#reveal').onclick=()=>{",
        "$('#reveal').onclick=()=>{if(!D.rows.slice(20,30).every(done)){alert('추가 10개 고민의 판정을 모두 마친 뒤 결과를 볼 수 있습니다.');return}")
    page=replace_once(page,'<h2>검토 기준</h2>',
        '<h2>추가 10개 검토</h2><p>기존 20개 판정은 미리 불러왔습니다. 겹치지 않는 다음 10개를 검토한 뒤, 범위를 「누적 30개 고민」으로 바꾸면 합산 결과를 볼 수 있습니다. 이번에는 추가 10개가 모두 완료되기 전까지 집계를 숨깁니다.</p><h2>검토 기준</h2>')
    page=replace_once(page,"let bad=0,anyBad=0,anyGood=0;","let bad=0,anyBad=0,anyGood=0,good=0;")
    page=replace_once(page,"bad+=n;anyBad+=", "bad+=n;good+=v.filter(x=>x==='deliverable').length;anyBad+=")
    page=replace_once(page,'inappropriate_quotes:bad,total_quotes:',
        'inappropriate_quotes:bad,deliverable_quotes:good,deliverable_rate:rows.length?good/(5*rows.length):null,total_quotes:')
    page=replace_once(page,'<th>Top 5당 부적절 수 ↓</th>', '<th>건넬 만함 비율 ↑</th><th>Top 5당 부적절 수 ↓</th>')
    page=replace_once(page,'<td>${x.mean_inappropriate_per_top5.toFixed(2)} / 5</td>',
        '<td>${x.deliverable_quotes}/${x.total_quotes} (${(100*x.deliverable_rate).toFixed(1)}%)</td><td>${x.mean_inappropriate_per_top5.toFixed(2)} / 5</td>')
    page=replace_once(page,"a.download='blind_top5_human_review.json'","a.download='blind_top5_human_review_30.json'")
    out=ROOT/'results/blind_top5_next10_20261003';out.mkdir(parents=True,exist_ok=False)
    encoded=json.dumps(data,ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    (out/'blind_review.html').write_text(page.replace('__DATA__',encoded),encoding='utf-8')
    (out/'review_manifest.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'html':str(out/'blind_review.html'),'new_worries':len(next_ids),
                      'new_quotes':sum(len(r['quotes']) for r in data['rows'][20:30]),'retained_records':len(review['records'])},ensure_ascii=False))


if __name__=='__main__':main()
