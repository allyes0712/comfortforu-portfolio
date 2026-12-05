"""Judge per-Worry top-50 Quotes with resumable Worry-level journals."""

from __future__ import annotations

import argparse
from collections import deque
from dataclasses import replace
from contextlib import contextmanager
import hashlib
import inspect
import json
import msvcrt
from pathlib import Path
import re
import sys
import time
import traceback

from threadpoolctl import threadpool_limits

AI_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_ROOT))

from retrieve.case_label_rerank import CaseLabelRerankConfig, score_case_label_pair
from retrieve.judge_quote_worry_pairs import (
    DEFAULT_CONFIG, PROMPT_VERSION, build_prompt, create_text_generator,
    judge_pair, load_pipeline_config, model_config, utc_now,
)
from retrieve.records import context
from retrieve_emb.build_worry_quote_pilot import rank_quotes_for_worry
from retrieve_emb.cluster_worries import DEFAULT_CANDIDATES, DEFAULT_QUOTES, DEFAULT_WORRIES, read_jsonl
from retrieve_emb.embedding_cache import embedding_cache_path, load_embeddings, save_embeddings
from retrieve_emb.dataset_io import read_records, validate_corpus
from retrieve_emb.embed_masked_worries import ollama_embed as embed_cases

DEFAULT_OUTPUT = DEFAULT_CANDIDATES / "worry_quote_top50_full"
MODEL = "qwen3-embedding:8b"
SAMPLE_ID = re.compile(r"[A-Za-z0-9_-]+\Z")


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def replace_with_retry(temporary: Path, path: Path) -> None:
    for attempt in range(10):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.2 * (attempt + 1))


def atomic_text(path: Path, value: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(value, encoding="utf-8")
    replace_with_retry(temporary, path)


@contextmanager
def run_lock(output: Path):
    output.mkdir(parents=True, exist_ok=True)
    with (output / "run.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise RuntimeError(f"Another Judge process is using {output}") from error
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def checkpoint_path(output: Path, sample_id: str) -> Path:
    if not SAMPLE_ID.fullmatch(sample_id):
        raise ValueError(f"Unsafe sample_id for checkpoint filename: {sample_id}")
    return output / "checkpoints" / f"{sample_id}.jsonl"


def read_checkpoint(path: Path, sample_id: str, top_k: int) -> dict[int, dict]:
    rows: dict[int, dict] = {}
    if not path.exists():
        return rows
    with path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"Incomplete checkpoint line: {path}:{line_number}") from error
            rank = row.get("rank")
            if (row.get("sample_id") != sample_id or type(rank) is not int
                    or not 1 <= rank <= top_k or rank in rows):
                raise ValueError(f"Invalid checkpoint row: {path}:{line_number}")
            rows[rank] = row
    if set(rows) != set(range(1, len(rows) + 1)):
        raise ValueError(f"Checkpoint ranks must be an ordered prefix: {path}")
    return rows


def append_checkpoint(path: Path, row: dict) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as target:
        target.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def checkpoint_counts(rows: dict[int, dict]) -> tuple[int, int, int]:
    approved = sum(
        bool(row.get("validation", {}).get("valid") and row["judgment"]["appropriate"])
        for row in rows.values()
    )
    failed = sum(not row.get("validation", {}).get("valid") for row in rows.values())
    return len(rows), approved, failed


def scan_progress(output: Path, worries: list[dict], top_k: int) -> dict:
    processed = approved = failed = finished = 0
    recent: deque[dict] = deque(maxlen=10)
    for worry in worries:
        sample_id = str(worry["sample_id"])
        rows = read_checkpoint(checkpoint_path(output, sample_id), sample_id, top_k)
        count, yes, errors = checkpoint_counts(rows)
        processed += count
        approved += yes
        failed += errors
        if count == top_k:
            finished += 1
            recent.append({"sample_id": sample_id, "approved": yes, "failed": errors})
    return {
        "completed_pairs": processed, "approved_pairs": approved,
        "failed_pairs": failed, "completed_worries": finished,
        "recent_worries": list(recent),
    }


PAGE = '''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="30">
<title>Worry-Quote Judge 진행 현황</title><style>*{box-sizing:border-box}body{margin:0;background:#f5f7f6;color:#243337;font:14px/1.5 system-ui,sans-serif;letter-spacing:0}
main{max-width:1050px;margin:auto;padding:28px 20px}h1{font-size:22px;margin:0 0 4px}h2{font-size:15px;margin:24px 0 9px}.muted{color:#647579}
.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:15px;margin:25px 0}.metrics div{border-top:1px solid #cbdad5;padding-top:8px}.metrics strong{display:block;font-size:23px;line-height:1.3}.metrics span{color:#637276;font-size:12px}
.track{height:13px;background:#dfe9e5}.track i{display:block;height:100%;background:#238267}table{border-collapse:collapse;width:100%;background:#fff}th,td{padding:10px 12px;text-align:left;border-bottom:1px solid #e0e7e4}th{font-size:12px;color:#526668;background:#ecf2ef}
.state{font-weight:700;color:#176d55}.foot{margin-top:18px;color:#647579;font-size:12px}@media(max-width:600px){.metrics{grid-template-columns:repeat(2,minmax(0,1fr))}main{padding:18px 15px}}
</style><main><h1>Worry-Quote Judge 진행 현황</h1><p class="muted"><span id="state"></span> · <span id="model"></span> · <span id="updated"></span></p>
<div class="metrics"><div><strong id="pairs"></strong><span>판정 쌍</span></div><div><strong id="worries"></strong><span>완료 Worry</span></div><div><strong id="approved"></strong><span>승인 연결</span></div><div><strong id="failed"></strong><span>검증 실패</span></div></div>
<div class="track" role="progressbar" aria-label="전체 진행률" id="progress"><i id="fill"></i></div><p class="muted" id="rate"></p>
<p class="muted" id="error" hidden></p>
<h2>최근 완료 Worry</h2><table><thead><tr><th>Worry ID</th><th>승인</th><th>실패</th></tr></thead><tbody id="recent"></tbody></table>
<p class="foot">30초마다 새로고침됩니다. 예상 잔여 시간은 현재 처리 속도 기준입니다.</p></main><script id="progress-data" type="application/json">__DATA__</script><script>
const d=JSON.parse(document.querySelector('#progress-data').textContent),$=id=>document.getElementById(id),fmt=new Intl.NumberFormat('ko-KR');
$('state').textContent={running:'진행 중',paused:'일시 정지',completed:'완료',prepared:'준비됨',failed:'오류'}[d.state]||d.state;
$('model').textContent=d.judge_model;$('updated').textContent=d.updated_at;$('pairs').textContent=`${fmt.format(d.completed_pairs)} / ${fmt.format(d.target_pairs)}`;
$('worries').textContent=`${fmt.format(d.completed_worries)} / ${fmt.format(d.target_worries)}`;$('approved').textContent=fmt.format(d.approved_pairs);$('failed').textContent=fmt.format(d.failed_pairs);
const percent=d.target_pairs?100*d.completed_pairs/d.target_pairs:0;$('fill').style.width=`${percent}%`;$('progress').setAttribute('aria-valuenow',String(percent.toFixed(1)));$('progress').setAttribute('aria-valuemin','0');$('progress').setAttribute('aria-valuemax','100');
const eta=d.estimated_remaining_seconds==null?'계산 중':`${(d.estimated_remaining_seconds/3600).toFixed(1)}시간`;
$('rate').textContent=`${percent.toFixed(1)}% · ${d.pairs_per_hour==null?'속도 계산 중':fmt.format(Math.round(d.pairs_per_hour))+'쌍/시간'} · 예상 잔여 ${eta}${d.current_worry?' · 현재 '+d.current_worry:''}`;
if(d.error){$('error').hidden=false;$('error').textContent=d.error}
for(const item of [...d.recent_worries].reverse()){const tr=document.createElement('tr');for(const value of [item.sample_id,item.approved,item.failed]){const td=document.createElement('td');td.textContent=value;tr.append(td)}$('recent').append(tr)}
</script></html>'''


def write_progress(output: Path, progress: dict) -> None:
    progress["updated_at"] = utc_now()
    elapsed = progress["active_seconds"]
    completed = progress["completed_pairs"]
    remaining = progress["target_pairs"] - completed
    progress["pairs_per_hour"] = completed / elapsed * 3600 if elapsed > 0 and completed else None
    progress["estimated_remaining_seconds"] = (
        remaining * elapsed / completed if completed >= 100 and elapsed > 0 else None
    )
    atomic_text(output / "progress.json", json.dumps(progress, ensure_ascii=False, indent=2) + "\n")
    embedded = json.dumps(progress, ensure_ascii=False, separators=(",", ":"))
    embedded = embedded.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    atomic_text(output / "progress.html", PAGE.replace("__DATA__", embedded))


def finalize(output: Path, worries: list[dict], top_k: int) -> dict:
    approved_path = output / "approved_pairs.jsonl"
    safe_path = output / "safe_quote_ids_by_worry.jsonl"
    approved_tmp = approved_path.with_suffix(".jsonl.tmp")
    safe_tmp = safe_path.with_suffix(".jsonl.tmp")
    approved_count = 0
    with approved_tmp.open("w", encoding="utf-8", newline="\n") as approved_file, safe_tmp.open("w", encoding="utf-8", newline="\n") as safe_file:
        for worry in worries:
            sample_id = str(worry["sample_id"])
            rows = read_checkpoint(checkpoint_path(output, sample_id), sample_id, top_k)
            if len(rows) != top_k:
                raise ValueError(f"Cannot finalize incomplete Worry: {sample_id}")
            safe_ids = []
            for row in rows.values():
                if row.get("validation", {}).get("valid") and row["judgment"]["appropriate"]:
                    approved_file.write(json.dumps(row, ensure_ascii=False) + "\n")
                    safe_ids.append(row["quote_id"])
                    approved_count += 1
            safe_file.write(json.dumps({"sample_id": sample_id, "safe_quote_ids": safe_ids}, ensure_ascii=False) + "\n")
    replace_with_retry(approved_tmp, approved_path)
    replace_with_retry(safe_tmp, safe_path)
    return {"approved_pairs": approved_count, "worries": len(worries)}


def _run_unlocked(
    output: Path = DEFAULT_OUTPUT,
    worries_path: Path = DEFAULT_WORRIES,
    quotes_path: Path = DEFAULT_QUOTES,
    top_k: int = 50,
    model: str = MODEL,
    resume: bool = False,
    max_pairs: int | None = None,
    prepare_only: bool = False,
    cache_dir: Path | None = None,
    config_path_override: Path = DEFAULT_CONFIG,
) -> dict:
    if max_pairs is not None and max_pairs < 1:
        raise ValueError("max_pairs must be positive")
    worries = validate_corpus(read_records(worries_path), "worry")
    quotes = validate_corpus(read_records(quotes_path), "quote")
    for row in worries:
        checkpoint_path(output, row["sample_id"])
    if not 1 <= top_k <= len(quotes):
        raise ValueError("top_k must be between 1 and the Quote count")
    worry_ids = [str(row["sample_id"]) for row in worries]
    quote_ids = [str(row["quote_id"]) for row in quotes]
    if len(set(worry_ids)) != len(worries) or len(set(quote_ids)) != len(quotes):
        raise ValueError("Worry and Quote IDs must be unique")
    worry_cases, quote_cases = [context(row) for row in worries], [context(row) for row in quotes]
    texts = list(dict.fromkeys(worry_cases + quote_cases))
    cache = embedding_cache_path(cache_dir or DEFAULT_CANDIDATES / "embeddings", model, texts)
    config = load_pipeline_config(config_path_override)
    judge_config = model_config(config, "analysis", None)
    contract = {
        "worries": str(worries_path.resolve()), "worries_sha256": digest(worries_path),
        "quotes": str(quotes_path.resolve()), "quotes_sha256": digest(quotes_path),
        "embedding_cache": str(cache.resolve()), "embedding_model": model,
        "top_k": top_k, "rerank_config": CaseLabelRerankConfig(top_k=top_k).__dict__,
        "rerank_sha256": hashlib.sha256((
            inspect.getsource(rank_quotes_for_worry) + inspect.getsource(score_case_label_pair)
        ).encode("utf-8")).hexdigest(),
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": hashlib.sha256(inspect.getsource(build_prompt).encode("utf-8")).hexdigest(),
        "judge_config_sha256": digest(config_path_override),
        "judge_model": judge_config["name_or_path"],
        "backend": judge_config.get("backend", "hf"), "seed": 3407,
    }
    config_path = output / "run_config.json"
    if resume:
        if not config_path.exists() or json.loads(config_path.read_text(encoding="utf-8"))["contract"] != contract:
            raise ValueError("Resume input, ranking, prompt, or model differs from saved run")
        previous = json.loads((output / "progress.json").read_text(encoding="utf-8"))
    else:
        if output.exists() and any(path.name != "run.lock" for path in output.iterdir()):
            raise FileExistsError(f"Output exists; use --resume: {output}")
        (output / "checkpoints").mkdir(parents=True, exist_ok=True)
        atomic_text(config_path, json.dumps({"contract": contract, "created_at": utc_now()}, ensure_ascii=False, indent=2) + "\n")
        previous = {"active_seconds": 0.0}
    counts = scan_progress(output, worries, top_k)
    progress = {
        "state": "prepared" if prepare_only else "running",
        "judge_model": judge_config["name_or_path"],
        "target_worries": len(worries), "target_pairs": len(worries) * top_k,
        "current_worry": None,
        "active_seconds": float(previous["active_seconds"]),
        **counts,
    }
    write_progress(output, progress)
    if prepare_only or progress["completed_pairs"] == progress["target_pairs"]:
        if progress["completed_pairs"] == progress["target_pairs"]:
            finalize(output, worries, top_k)
            progress["state"] = "completed"
            write_progress(output, progress)
        return progress
    if not cache.exists():
        import numpy as np
        batches = [embed_cases(texts[start:start + 32], model, "http://127.0.0.1:11434")
                   for start in range(0, len(texts), 32)]
        save_embeddings(cache, model, texts, np.vstack(batches))
    matrix = load_embeddings(cache, model, texts)
    positions = {value: index for index, value in enumerate(texts)}
    quote_vectors = matrix[[positions[value] for value in quote_cases]]
    rerank_config = replace(CaseLabelRerankConfig(), top_k=top_k)
    generator = None
    processed_this_run = 0
    consecutive_failures = 0
    started = time.monotonic()
    previous_active = progress["active_seconds"]
    try:
        with threadpool_limits(limits=4):
            for worry_index, worry in enumerate(worries):
                sample_id = str(worry["sample_id"])
                path = checkpoint_path(output, sample_id)
                saved = read_checkpoint(path, sample_id, top_k)
                if len(saved) == top_k:
                    continue
                progress["current_worry"] = sample_id
                pairs = rank_quotes_for_worry(
                    worry, quotes, quote_vectors, matrix[positions[context(worry)]],
                    top_k, rerank_config,
                )
                for rank, row in saved.items():
                    if row["pair_id"] != pairs[rank - 1]["pair_id"]:
                        raise ValueError(f"Candidate ranking changed for {sample_id} rank {rank}")
                for pair in pairs[len(saved):]:
                    if generator is None:
                        generator = create_text_generator(judge_config)
                    judgment, validation = judge_pair(
                        generator, pair,
                        seed=3407 + (worry_index * top_k + pair["rank"] - 1) * 100,
                        max_retries=3,
                    )
                    result = {
                        **pair, "judgment": judgment, "validation": validation,
                        "judge_model": judge_config["name_or_path"],
                        "prompt_version": PROMPT_VERSION, "judged_at": utc_now(),
                    }
                    append_checkpoint(path, result)
                    saved[pair["rank"]] = result
                    progress["completed_pairs"] += 1
                    progress["approved_pairs"] += bool(validation["valid"] and judgment["appropriate"])
                    progress["failed_pairs"] += not validation["valid"]
                    processed_this_run += 1
                    consecutive_failures = 0 if validation["valid"] else consecutive_failures + 1
                    if consecutive_failures >= 5:
                        raise RuntimeError("Five consecutive Judge failures; check the model before resuming")
                    if processed_this_run % 10 == 0:
                        progress["active_seconds"] = previous_active + time.monotonic() - started
                        write_progress(output, progress)
                        print(f"[PROGRESS] {progress['completed_pairs']:,}/{progress['target_pairs']:,} approved={progress['approved_pairs']:,}", flush=True)
                    if max_pairs is not None and processed_this_run >= max_pairs:
                        break
                if len(saved) == top_k:
                    _, yes, errors = checkpoint_counts(saved)
                    progress["completed_worries"] += 1
                    progress["recent_worries"] = (progress["recent_worries"] + [
                        {"sample_id": sample_id, "approved": yes, "failed": errors}
                    ])[-10:]
                    progress["active_seconds"] = previous_active + time.monotonic() - started
                    write_progress(output, progress)
                if max_pairs is not None and processed_this_run >= max_pairs:
                    break
        progress["state"] = "completed" if progress["completed_pairs"] == progress["target_pairs"] else "paused"
        progress["current_worry"] = None
        progress["active_seconds"] = previous_active + time.monotonic() - started
        if progress["state"] == "completed":
            finalize(output, worries, top_k)
        write_progress(output, progress)
        return progress
    except BaseException:
        progress["state"] = "failed"
        progress["active_seconds"] = previous_active + time.monotonic() - started
        write_progress(output, progress)
        raise


def run(
    output: Path = DEFAULT_OUTPUT,
    worries_path: Path = DEFAULT_WORRIES,
    quotes_path: Path = DEFAULT_QUOTES,
    top_k: int = 50,
    model: str = MODEL,
    resume: bool = False,
    max_pairs: int | None = None,
    prepare_only: bool = False,
    cache_dir: Path | None = None,
    config_path_override: Path = DEFAULT_CONFIG,
) -> dict:
    with run_lock(output):
        try:
            return _run_unlocked(
                output, worries_path, quotes_path, top_k, model,
                resume, max_pairs, prepare_only,
                cache_dir, config_path_override,
            )
        except BaseException:
            status_path = output / "progress.json"
            if status_path.exists():
                progress = json.loads(status_path.read_text(encoding="utf-8"))
                progress["state"] = "failed"
                progress["error"] = traceback.format_exc().splitlines()[-1]
                write_progress(output, progress)
                atomic_text(output / "error.log", traceback.format_exc())
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--worries", type=Path, default=DEFAULT_WORRIES)
    parser.add_argument("--quotes", type=Path, default=DEFAULT_QUOTES)
    parser.add_argument("--top-k", type=int, default=50)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--max-pairs", type=int)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--embedding-model", default=MODEL)
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    result = run(args.output_dir, args.worries, args.quotes, args.top_k, model=args.embedding_model,
                 resume=args.resume, max_pairs=args.max_pairs, prepare_only=args.prepare_only,
                 cache_dir=args.cache_dir, config_path_override=args.config)
    print(f"[DONE] state={result['state']} pairs={result['completed_pairs']:,}/{result['target_pairs']:,}", flush=True)
