"""Cluster Worry case embeddings and audit Quote-Judge coverage by cluster."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.cluster import MiniBatchKMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import normalize
from threadpoolctl import threadpool_limits


AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))

from retrieve.records import context, metadata
from retrieve_emb.embedding_cache import embedding_cache_path, load_embeddings


DEFAULT_WORRIES = AI_ROOT / "data/labeled/worries/persona_situation_panel/persona1000_situation13_s3407/all_results.jsonl"
DEFAULT_QUOTES = AI_ROOT / "data/labeled/quotes/legacy_quote_dual_flow_v3_all/labeled_quotes.jsonl"
DEFAULT_CANDIDATES = AI_ROOT / "data/retrieved/quote_worry_candidates"
DEFAULT_JUDGE = DEFAULT_CANDIDATES / "judged_top50_N500"
DEFAULT_OUTPUT = DEFAULT_CANDIDATES / "worry_clusters_n500_top50"


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as target:
        for row in rows:
            target.write(json.dumps(row, ensure_ascii=False) + "\n")


def coverage_counts(judge_dir: Path, worry_ids: set[str]) -> tuple[Counter, Counter]:
    completed = read_jsonl(judge_dir / "all_judged_pairs.jsonl")
    failures_path = judge_dir / "failures.jsonl"
    failures = read_jsonl(failures_path) if failures_path.exists() else []
    exposed = Counter(str(row["sample_id"]) for row in completed + failures)
    approved = Counter(
        str(row["sample_id"]) for row in completed if row["judgment"]["appropriate"]
    )
    unknown = set(exposed) - worry_ids
    if unknown:
        raise ValueError(f"Judge results contain unknown Worry IDs: {sorted(unknown)[:5]}")
    return exposed, approved


def summarize_cluster(
    cluster_id: int,
    indices: np.ndarray,
    vectors: np.ndarray,
    center: np.ndarray,
    worries: list[dict],
    exposed: Counter,
    approved: Counter,
) -> dict:
    ids = [str(worries[index]["sample_id"]) for index in indices]
    situations = Counter(
        label for index in indices for label in metadata(worries[index])["situation"]
    )
    similarities = vectors[indices] @ normalize(center.reshape(1, -1))[0]
    ordered = indices[np.argsort(-similarities, kind="stable")]

    def examples(selected: np.ndarray) -> list[dict]:
        return [
            {
                "sample_id": str(worries[index]["sample_id"]),
                "worry": worries[index]["worry"],
                "summary": context(worries[index]),
                "approved_quotes": approved[str(worries[index]["sample_id"])],
            }
            for index in selected[:4]
        ]

    unexposed = np.asarray(
        [index for index in ordered if not exposed[str(worries[index]["sample_id"])]],
        dtype=int,
    )
    exposed_count = sum(bool(exposed[sample_id]) for sample_id in ids)
    approved_count = sum(bool(approved[sample_id]) for sample_id in ids)
    return {
        "cluster_id": cluster_id,
        "size": len(ids),
        "exposed": exposed_count,
        "unexposed": len(ids) - exposed_count,
        "approved_worries": approved_count,
        "exposed_unapproved": exposed_count - approved_count,
        "approved_pairs": sum(approved[sample_id] for sample_id in ids),
        "exposure_rate": exposed_count / len(ids),
        "approval_rate": approved_count / len(ids),
        "top_situations": situations.most_common(4),
        "examples": examples(ordered),
        "unexposed_examples": examples(unexposed),
    }


PAGE = r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>걱정 군집과 명언 연결 현황</title><style>
:root{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;letter-spacing:0;color:#213033;background:#f5f7f7}
*{box-sizing:border-box}body{margin:0;font-size:14px;line-height:1.55}
header{background:#fff;border-bottom:1px solid #d8e1df}.wrap{max-width:1420px;margin:auto;padding:20px 24px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:0 0 12px}h3{font-size:13px;margin:18px 0 6px;color:#42585b}
.muted{color:#637477}.meta{margin:0;color:#637477}.counts{display:flex;gap:24px;flex-wrap:wrap;margin-top:17px}
.counts span{color:#526467}.counts strong{font-size:19px;margin-right:5px;color:#213033}.counts .unexposed strong{color:#b44c3d}.counts .approved strong{color:#17765e}
.controls{display:flex;align-items:end;flex-wrap:wrap;gap:12px;margin:0 0 16px}.field{display:flex;flex-direction:column;gap:4px;font-size:12px;font-weight:600;color:#526467}
input,select,button{font:inherit;letter-spacing:0}input,select{height:38px;border:1px solid #c6d2d0;border-radius:4px;background:#fff;padding:6px 9px;color:#213033}
input[type=search]{width:min(360px,100%)}button{border:1px solid #c6d2d0;border-radius:4px;background:#fff;padding:7px 11px;color:#213033;cursor:pointer}
button[aria-pressed=true]{background:#176b5b;border-color:#176b5b;color:#fff}button:focus-visible,input:focus,select:focus{outline:2px solid #16836e;outline-offset:1px}
.tabs{display:flex;gap:4px;margin-right:8px}.table-wrap{overflow-x:auto;background:#fff;border:1px solid #d8e1df;border-radius:5px}
table{border-collapse:collapse;width:100%;min-width:850px}th{text-align:left;background:#edf2f1;color:#425659;font-size:12px;padding:10px 12px}
td{border-top:1px solid #e5eae9;padding:10px 12px;vertical-align:top}td:nth-child(2),td:nth-child(3),td:nth-child(4){font-variant-numeric:tabular-nums}
.cluster-button{border:0;padding:0;background:none;color:#176b5b;font-weight:700;text-decoration:underline;text-underline-offset:3px}
.bar{display:block;width:95px;height:5px;margin-top:5px;background:#e7eceb}.bar i{display:block;height:100%;background:#218470}
.detail{border-top:1px solid #d8e1df;margin-top:20px;padding-top:20px}.detail[hidden]{display:none}.detail-grid{display:grid;grid-template-columns:1fr 1fr;gap:24px}
.example{border-top:1px solid #dde5e3;padding:10px 0}.example p{margin:4px 0}.example small{color:#647578}
.empty{text-align:center;padding:30px;color:#637477}
@media(max-width:680px){.wrap{padding:16px}.counts{gap:10px 18px}.controls{align-items:stretch}.detail-grid{grid-template-columns:1fr}input[type=search]{width:100%}}
</style></head><body>
<header><div class="wrap"><h1>걱정 군집과 명언 연결 현황</h1><p class="meta">Worry summary · <span id="model"></span> · Judge <span id="judge"></span></p>
<div class="counts"><span><strong id="total"></strong>걱정</span><span class="unexposed"><strong id="unexposed"></strong>후보 미진입</span><span><strong id="unapproved"></strong>진입 후 미승인</span><span class="approved"><strong id="approved"></strong>승인 연결</span></div></div></header>
<main class="wrap"><div class="controls"><div id="tabs" class="tabs" role="group" aria-label="군집 수"></div>
<label class="field">정렬<select id="sort"><option value="approval">승인률 낮은 순</option><option value="size">규모 큰 순</option><option value="unexposed">미노출 많은 순</option><option value="id">번호순</option></select></label>
<label class="field">검색<input id="search" type="search" placeholder="상황 라벨, 대표 걱정"></label><span id="metric" class="muted"></span></div>
<div class="table-wrap"><table><thead><tr><th>군집</th><th>걱정 수</th><th>후보 진입</th><th>승인 연결</th><th>주요 상황</th><th>대표 걱정</th></tr></thead><tbody id="clusters"></tbody></table><div id="empty" class="empty" hidden>검색 결과가 없습니다.</div></div>
<section id="detail" class="detail" hidden><h2 id="detail-title"></h2><p id="detail-stats" class="muted"></p><div class="detail-grid"><div><h3>대표 걱정</h3><div id="examples"></div></div><div><h3>명언 후보에 들지 못한 걱정</h3><div id="unexposed-examples"></div></div></div></section>
</main><script id="cluster-data" type="application/json">__CLUSTER_DATA__</script><script>
const data=JSON.parse(document.querySelector('#cluster-data').textContent),$=id=>document.getElementById(id),fmt=new Intl.NumberFormat('ko-KR');
const counts=Object.keys(data.results).map(Number).sort((a,b)=>a-b);let k=counts[0],selected=null;const totals=data.coverage;
$('model').textContent=data.model;$('judge').textContent=data.judge_run;
for(const name of ['total','unexposed','unapproved','approved'])$(name).textContent=fmt.format(totals[name]);
function cell(row,value){const td=document.createElement('td');td.textContent=value;row.append(td);return td}
function renderExamples(id,items){const container=$(id);container.replaceChildren();if(!items.length){container.textContent='해당 없음';return}for(const item of items){const article=document.createElement('div');article.className='example';const label=document.createElement('small');label.textContent=`${item.sample_id} · 승인 명언 ${item.approved_quotes}개`;article.append(label);const p=document.createElement('p');p.textContent=item.worry;article.append(p);container.append(article)}}
function showDetail(cluster){selected=cluster.cluster_id;$('detail').hidden=false;$('detail-title').textContent=`${k}개 군집 · #${cluster.cluster_id}`;$('detail-stats').textContent=`걱정 ${fmt.format(cluster.size)}개 · 후보 미진입 ${fmt.format(cluster.unexposed)}개 · 진입 후 미승인 ${fmt.format(cluster.exposed_unapproved)}개 · 승인 연결 ${fmt.format(cluster.approved_worries)}개 · 승인 쌍 ${fmt.format(cluster.approved_pairs)}개`;renderExamples('examples',cluster.examples);renderExamples('unexposed-examples',cluster.unexposed_examples)}
function render(){
  const result=data.results[String(k)],query=$('search').value.trim().toLocaleLowerCase(),sort=$('sort').value;
  let clusters=result.clusters.filter(c=>!query||[...c.top_situations.map(x=>x[0]),...c.examples.map(x=>x.worry),...c.unexposed_examples.map(x=>x.worry)].some(x=>x.toLocaleLowerCase().includes(query)));
  clusters.sort((a,b)=>sort==='size'?b.size-a.size:sort==='unexposed'?b.unexposed-a.unexposed:sort==='id'?a.cluster_id-b.cluster_id:a.approval_rate-b.approval_rate||b.size-a.size);
  const body=$('clusters');body.replaceChildren();for(const c of clusters){const tr=document.createElement('tr');const id=document.createElement('td');const button=document.createElement('button');button.type='button';button.className='cluster-button';button.textContent=`#${c.cluster_id}`;button.addEventListener('click',()=>showDetail(c));id.append(button);tr.append(id);cell(tr,fmt.format(c.size));
    for(const rate of [c.exposure_rate,c.approval_rate]){const td=cell(tr,`${(rate*100).toFixed(1)}%`);const bar=document.createElement('span');bar.className='bar';const fill=document.createElement('i');fill.style.width=`${(rate*100).toFixed(1)}%`;bar.append(fill);td.append(bar)}
    cell(tr,c.top_situations.slice(0,3).map(x=>x[0]).join(' · ')||'—');const preview=c.examples[0]?.worry||'';cell(tr,preview.length>140?preview.slice(0,140)+'…':preview||'—');body.append(tr)}
  $('empty').hidden=clusters.length!==0;$('metric').textContent=`${clusters.length}개 군집 · silhouette ${result.silhouette.toFixed(3)}`;
  for(const value of counts)$('k'+value).setAttribute('aria-pressed',String(k===value));
  if(selected!==null){const current=result.clusters.find(c=>c.cluster_id===selected);if(current)showDetail(current);else $('detail').hidden=true}
}
for(const value of counts){const button=document.createElement('button');button.id='k'+value;button.type='button';button.textContent=`${value}개`;button.addEventListener('click',()=>{k=value;selected=null;$('detail').hidden=true;render()});$('tabs').append(button)}
$('sort').addEventListener('change',render);$('search').addEventListener('input',render);render();
</script></body></html>'''


def build_report(
    worries_path: Path = DEFAULT_WORRIES,
    quotes_path: Path = DEFAULT_QUOTES,
    judge_dir: Path = DEFAULT_JUDGE,
    output_dir: Path = DEFAULT_OUTPUT,
    model: str = "qwen3-embedding:8b",
    cluster_counts: tuple[int, ...] = (50, 100),
    components: int = 64,
    seed: int = 3407,
) -> dict:
    worries, quotes = read_jsonl(worries_path), read_jsonl(quotes_path)
    worry_ids = [str(row["sample_id"]) for row in worries]
    if len(set(worry_ids)) != len(worry_ids):
        raise ValueError("Duplicate Worry sample_id")
    worry_cases = [context(row) for row in worries]
    quote_cases = [context(row) for row in quotes]
    if not all(worry_cases) or not all(quote_cases):
        raise ValueError("Worry summary and Quote case must not be empty")
    texts = list(dict.fromkeys(worry_cases + quote_cases))
    cache_path = embedding_cache_path(DEFAULT_CANDIDATES / "embeddings", model, texts)
    matrix = load_embeddings(cache_path, model, texts)
    positions = {value: index for index, value in enumerate(texts)}
    worry_vectors = matrix[[positions[value] for value in worry_cases]]
    exposed, approved = coverage_counts(judge_dir, set(worry_ids))
    print(f"Loaded {len(worries):,} Worry vectors from {cache_path}", flush=True)

    with threadpool_limits(limits=4):
        reduced = TruncatedSVD(n_components=components, n_iter=3, random_state=seed).fit_transform(worry_vectors)
        reduced = normalize(reduced).astype(np.float32)
        print(f"Projected embeddings to {components} dimensions", flush=True)
        results = {}
        for count in cluster_counts:
            if not 1 < count < len(worries):
                raise ValueError("Cluster count must be between 2 and the Worry count")
            clusterer = MiniBatchKMeans(
                n_clusters=count, batch_size=1024, n_init=5,
                max_iter=100, random_state=seed,
            )
            labels = clusterer.fit_predict(reduced)
            silhouette = float(silhouette_score(
                reduced, labels, metric="cosine", sample_size=min(1200, len(worries)),
                random_state=seed,
            ))
            clusters = [
                summarize_cluster(
                    cluster_id, np.flatnonzero(labels == cluster_id), reduced,
                    clusterer.cluster_centers_[cluster_id], worries, exposed, approved,
                )
                for cluster_id in range(count)
                if np.any(labels == cluster_id)
            ]
            assignments = [
                {
                    "sample_id": sample_id,
                    "cluster_id": int(label),
                    "exposed_pairs": exposed[sample_id],
                    "approved_quotes": approved[sample_id],
                    "situation": sorted(metadata(row)["situation"]),
                    "summary": worry_cases[index],
                    "worry": row["worry"],
                }
                for index, (sample_id, label, row) in enumerate(zip(worry_ids, labels, worries))
            ]
            write_jsonl(output_dir / f"assignments_k{count}.jsonl", assignments)
            results[str(count)] = {"silhouette": silhouette, "clusters": clusters}
            print(f"k={count}: silhouette={silhouette:.3f}, clusters={len(clusters)}", flush=True)

    coverage = {
        "total": len(worries),
        "unexposed": sum(not exposed[sample_id] for sample_id in worry_ids),
        "unapproved": sum(bool(exposed[sample_id]) and not approved[sample_id] for sample_id in worry_ids),
        "approved": sum(bool(approved[sample_id]) for sample_id in worry_ids),
    }
    report = {
        "model": model,
        "cache": str(cache_path),
        "judge_run": judge_dir.name,
        "worries": str(worries_path),
        "coverage": coverage,
        "components": components,
        "seed": seed,
        "results": results,
    }
    write_json(output_dir / "summary.json", report)
    embedded = json.dumps(report, ensure_ascii=False, separators=(",", ":"))
    embedded = embedded.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    (output_dir / "review.html").write_text(PAGE.replace("__CLUSTER_DATA__", embedded), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worries", type=Path, default=DEFAULT_WORRIES)
    parser.add_argument("--quotes", type=Path, default=DEFAULT_QUOTES)
    parser.add_argument("--judge-dir", type=Path, default=DEFAULT_JUDGE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--model", default="qwen3-embedding:8b")
    parser.add_argument("--clusters", type=int, nargs="+", default=[50, 100])
    parser.add_argument("--components", type=int, default=64)
    parser.add_argument("--seed", type=int, default=3407)
    args = parser.parse_args()
    build_report(
        args.worries, args.quotes, args.judge_dir, args.output_dir, args.model,
        tuple(args.clusters), args.components, args.seed,
    )
