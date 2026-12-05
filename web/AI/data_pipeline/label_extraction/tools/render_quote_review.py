"""Render a completed or partial batch Quote run without invoking a model."""
import argparse
from collections import Counter
from html import escape
import json
from pathlib import Path


def render(root):
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((root / "checkpoints").glob("*.json"))]
    config = json.loads((root / "run_config.json").read_text(encoding="utf-8"))
    counts = {"total": config["count"], "processed": len(rows), "success": 0,
              "incomplete_or_failed": 0, "label_case_length_warnings": 0, "embedding_case_length_warnings": 0}
    distributions = {key: Counter() for key in ("situation", "behavior", "solution")}
    articles = []
    for row in rows:
        labels, profile = row.get("labels") or {}, row.get("profile") or {}
        valid = row.get("label_validation", {}).get("valid") and row.get("profile_validation", {}).get("valid")
        counts["success" if valid else "incomplete_or_failed"] += 1
        label_case, case = labels.get("case", ""), profile.get("case", "")
        warnings = []
        for name, content, key in (("일반 case", label_case, "label_case_length_warnings"),
                                    ("임베딩 case", case, "embedding_case_length_warnings")):
            if content and not 60 <= len(content) <= 120:
                counts[key] += 1
                warnings.append(f"{name} {len(content)}자")
        distributions["situation"].update(labels.get("situation", []))
        for key in ("behavior", "solution"):
            if profile.get(key):
                distributions[key].update([profile[key]])
        tag_text = " · ".join([*labels.get("situation", []), profile.get("behavior", ""), profile.get("solution", "")])
        status = "성공" if valid else "실패 또는 진행 중"
        source = row.get("source_metadata", {})
        meta = " · ".join(str(source.get(k) or "") for k in ("author", "source"))
        articles.append(f'''<article data-warning="{str(bool(warnings) or not valid).lower()}">
<header><strong>#{escape(str(row['quote_id']))}</strong><span>{status}</span></header>
<blockquote>{escape(row['quote'])}</blockquote><p class="meta">{escape(meta)}</p>
<p class="labels">{escape(tag_text)}</p>
<div class="cases"><section><h2>일반 case <small>{len(label_case)}자</small></h2><p>{escape(label_case)}</p></section>
<section><h2>임베딩 case <small>{len(case)}자</small></h2><p>{escape(case)}</p></section></div>
<p class="warning">{escape(' / '.join(warnings))}</p>
<details><summary>검증 기록</summary><pre>{escape(json.dumps({k: row.get(k) for k in ('label_validation', 'profile_validation')}, ensure_ascii=False, indent=2))}</pre></details>
</article>''')
    stats = {**counts, "distributions": {key: dict(value) for key, value in distributions.items()},
             "prompt_version": config["contract"]["prompt_version"], "model": config["contract"]["model"]["name_or_path"]}
    (root / "summary.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    page = '''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Quote 추출 결과</title><style>
*{box-sizing:border-box}body{margin:0;background:#f6f7f8;color:#202527;font:15px/1.65 system-ui,sans-serif;letter-spacing:0}
main{max-width:1100px;margin:auto;padding:24px}h1{font-size:24px;margin:0}h2{font-size:14px;margin:0 0 6px}small,.meta{color:#666}
.toolbar{position:sticky;top:0;background:#f6f7f8;padding:12px 0;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
input[type=search]{padding:10px;border:1px solid #bbb;min-width:180px;flex:1;font:inherit}
article{background:white;border:1px solid #d9dfe0;border-radius:6px;padding:20px;margin:14px 0;overflow-wrap:anywhere}
header{display:flex;justify-content:space-between;color:#496456}blockquote{margin:12px 0;font-size:18px}.labels{color:#285a83}
.cases{display:grid;grid-template-columns:1fr 1fr;gap:24px}.cases p{margin:0}.warning{color:#a04910}pre{white-space:pre-wrap;font-size:12px}
summary{cursor:pointer}@media(max-width:650px){main{padding:14px}.cases{grid-template-columns:1fr}article{padding:15px}}
</style><main><h1>Quote 추출 결과</h1>'''
    page += f"<p>{escape(stats['model'])} · {escape(stats['prompt_version'])} · 전체 {counts['total']} / 성공 {counts['success']} / 실패·진행 중 {counts['incomplete_or_failed']}</p>"
    page += '''<div class="toolbar"><input id="search" type="search" placeholder="원문·라벨·case 검색" aria-label="검색"><label><input id="warnings" type="checkbox"> 길이 경고·실패</label><span id="count"></span></div>'''
    page += "".join(articles) + '''</main><script>
const search=document.querySelector('#search'),warnings=document.querySelector('#warnings'),items=[...document.querySelectorAll('article')];
function filter(){let n=0;for(const item of items){item.hidden=!(item.textContent.toLowerCase().includes(search.value.toLowerCase())&&(!warnings.checked||item.dataset.warning==='true'));if(!item.hidden)n++}document.querySelector('#count').textContent=n+'건'}
search.addEventListener('input',filter);warnings.addEventListener('change',filter);filter();
</script></html>'''
    (root / "review.html").write_text(page, encoding="utf-8")
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(render(args.run_dir), ensure_ascii=False, indent=2))
