"""Train and compare E2B on held-out v2 teacher labels. All artifacts are local."""
import argparse
import hashlib
import json
import random
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "src"))
from worry_model.modeling import load_tokenizer, model_kwargs, model_loader, pretrained_source
from worry_model.schema_v2 import EMOTION_LABELS, SITUATION_LABELS

SPLITS = HERE.parent / "data/labeled/worries/persona_situation_panel/persona1000_situation13_s3407/splits"
SEED = 3407
FIELDS = {"emotion": EMOTION_LABELS, "situation": SITUATION_LABELS}
GUIDE = (
    "고민에서 감정과 상황을 골라 JSON 한 개만 출력하세요. 각각 primary는 가장 핵심인 라벨, "
    "secondary는 독립적인 두 번째 라벨이며 없으면 null입니다. 같은 라벨을 반복하지 마세요.\n"
    f"감정 후보: {', '.join(EMOTION_LABELS)}\n상황 후보: {', '.join(SITUATION_LABELS)}\n"
    '형식: {"emotion":{"primary":"…","secondary":null},"situation":{"primary":"…","secondary":null}}\n고민: '
)


def dump(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf8")
    temp.replace(path)


def sample(rows, per_situation):
    # Select on the original generation target, independent of either model's prediction.
    used = set()
    selected = []
    for category in SITUATION_LABELS:
        candidates = [r for r in rows if r["target_situation"] == category]
        candidates.sort(key=lambda r: hashlib.sha256(f"{SEED}/{r['sample_id']}".encode()).digest())
        group = []
        for row in candidates:
            if row["persona_id"] in used:
                continue
            used.add(row["persona_id"])
            group.append(row)
            if len(group) == per_situation:
                break
        if len(group) != per_situation:
            raise ValueError(f"Insufficient distinct personas for {category}")
        selected.extend(group)
    return selected


def target(row):
    return {field: {rank: row[f"{prefix}_{rank}"] for rank in ("primary", "secondary")}
            for field, prefix in (("emotion", "emotion"), ("situation", "predicted_situation"))}


def valid(obj):
    if not isinstance(obj, dict) or set(obj) != set(FIELDS):
        return False
    for field, labels in FIELDS.items():
        pair = obj[field]
        if not isinstance(pair, dict) or set(pair) != {"primary", "secondary"}:
            return False
        if pair["primary"] not in labels or pair["secondary"] not in (*labels, None) or pair["primary"] == pair["secondary"]:
            return False
    return True


def prompt_ids(tok, row):
    return tok.apply_chat_template(
        [{"role": "user", "content": GUIDE + row["worry"]}],
        tokenize=True, add_generation_prompt=True, enable_thinking=False, return_dict=False,
    )


def evaluate(model, tok, rows, out):
    import torch

    model.eval()
    results = []
    with torch.inference_mode():
        for row in rows:
            ids = torch.tensor([prompt_ids(tok, row)], device="cuda")
            output = model.generate(input_ids=ids, attention_mask=torch.ones_like(ids),
                                    do_sample=False, max_new_tokens=128, use_cache=True,
                                    pad_token_id=tok.pad_token_id)
            raw = tok.decode(output[0, ids.shape[1]:], skip_special_tokens=True).strip()
            try:
                prediction = json.loads(raw)
            except ValueError:
                prediction = None
            results.append({"id": row["sample_id"], "teacher": target(row), "prediction": prediction, "raw": raw})
    dump(out, results)
    return results


def train(model, tok, rows, out):
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import DataCollatorForSeq2Seq
    cfg = json.loads((HERE / "configs/base.json").read_text())["experiments"][0]
    model = get_peft_model(model, LoraConfig(task_type="CAUSAL_LM", r=cfg["r"], lora_alpha=cfg["lora_alpha"],
                                             lora_dropout=0.0, target_modules=cfg["target_modules"]))
    model.train()
    model.print_trainable_parameters()
    data = []
    turn_end = tok.convert_tokens_to_ids("<turn|>")
    if tok.convert_ids_to_tokens(turn_end) != "<turn|>":
        raise ValueError("Gemma turn-end token missing")
    for row in rows:
        prompt = prompt_ids(tok, row)
        answer = tok.encode(json.dumps(target(row), ensure_ascii=False, separators=(",", ":")),
                            add_special_tokens=False) + [turn_end]
        data.append({"input_ids": prompt + answer, "attention_mask": [1] * (len(prompt) + len(answer)),
                     "labels": [-100] * len(prompt) + answer})
    collate = DataCollatorForSeq2Seq(tok)
    optimizer = torch.optim.AdamW((p for p in model.parameters() if p.requires_grad), lr=0.0002)
    rng = random.Random(SEED)
    for epoch in range(2):
        rng.shuffle(data)
        for start in range(0, len(data), 2):
            batch = collate(data[start:start + 2]).to("cuda")
            loss = model(**batch, use_cache=False).loss
            if not torch.isfinite(loss):
                raise ValueError("Non-finite training loss")
            (loss / 2).backward()
            if (start // 2 + 1) % 2 == 0 or start + 2 >= len(data):
                torch.nn.utils.clip_grad_norm_((p for p in model.parameters() if p.requires_grad), 1.0)
                optimizer.step()
                optimizer.zero_grad(set_to_none=True)
            if start % 52 == 0:
                print(f"epoch={epoch + 1} rows={start}/{len(data)} loss={loss.item():.4f}", flush=True)
    model.save_pretrained(out)
    return model


def scores(row):
    strict = valid(row["prediction"])
    pred, gold = row["prediction"], row["teacher"]
    fence = re.fullmatch(r"```(?:json)?\s*\n(.*?)\n```", row["raw"].strip(), flags=re.S | re.I)
    if fence:
        try:
            pred = json.loads(fence.group(1))
        except ValueError:
            pred = None
    ok = valid(pred)
    res = {"strict_json_schema": int(strict), "decoded_schema": int(ok), "all_exact": int(ok and pred == gold)}
    for field in FIELDS:
        pair = pred.get(field) if isinstance(pred, dict) else None
        for rank in ("primary", "secondary"):
            res[f"{field}_{rank}"] = int(isinstance(pair, dict) and rank in pair and pair[rank] == gold[field][rank])
        res[f"{field}_pair"] = int(pair == gold[field])
    return res


def compare(before, after):
    if [(r["id"], r["teacher"]) for r in before] != [(r["id"], r["teacher"]) for r in after]:
        raise ValueError("Unpaired evaluation data")
    a, b = ([scores(r) for r in rows] for rows in (before, after))
    rng = np.random.default_rng(SEED)
    # Four independently sampled personas per generation stratum, kept paired across models.
    n = len(a)
    idx = (rng.integers(4, size=(10000, n // 4, 4)) + 4 * np.arange(n // 4)[None, :, None]).reshape(-1, n)
    summary = {}
    for key in a[0]:
        left, right = (np.array([r[key] for r in rows]) for rows in (a, b))
        diff = right - left
        summary[key] = {"n": n, "base_matches": int(left.sum()), "tuned_matches": int(right.sum()),
                        "delta": diff.mean(), "paired_bootstrap95": np.quantile(diff[idx].mean(1), [.025, .975]).tolist()}
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="run directory")
    parser.add_argument("--rescore", action="store_true", help="score saved paired predictions without inference")
    args = parser.parse_args()
    out = args.output
    if args.rescore:
        rows = [json.loads((out / name).read_text(encoding="utf8")) for name in ("base.json", "tuned.json")]
        dump(out / "metrics.json", compare(*rows))
        return
    from transformers import set_seed

    out.mkdir(parents=True, exist_ok=False)
    set_seed(SEED)
    data = {k: [json.loads(line) for line in (SPLITS / f"{k}.jsonl").read_text(encoding="utf8").splitlines()]
            for k in ("train", "validation", "test")}
    for key in ("persona_id", "sample_id", "worry"):
        a, b, c = ({r[key].strip() for r in rows} for rows in data.values())
        if a & b or a & c or b & c:
            raise ValueError(f"Split overlap: {key}")
    train_rows, test_rows = sample(data["train"], 16), sample(data["test"], 4)
    if not all(r["label_model"] == "gemma4:26b" and r["schema_version"] == "v2" and valid(target(r))
               for r in train_rows + test_rows):
        raise ValueError("Unexpected teacher or label schema")
    cfg = json.loads((HERE / "configs/base.json").read_text())["model"]
    dump(out / "manifest.json", {"teacher": "gemma4:26b", "student": cfg, "seed": SEED, "prompt": GUIDE,
         "epochs": 2, "learning_rate": 0.0002, "effective_batch": 4,
         "split_sha256": {k: hashlib.sha256((SPLITS / f"{k}.jsonl").read_bytes()).hexdigest() for k in data},
         "train_ids": [r["sample_id"] for r in train_rows], "test_ids": [r["sample_id"] for r in test_rows]})
    tok = load_tokenizer(cfg)
    model = model_loader(cfg).from_pretrained(pretrained_source(cfg), **model_kwargs(cfg)).to("cuda")
    print("Evaluating base", flush=True)
    before = evaluate(model, tok, test_rows, out / "base.json")
    print("Training label adapter", flush=True)
    model = train(model, tok, train_rows, out / "adapter")
    print("Evaluating trained adapter", flush=True)
    after = evaluate(model, tok, test_rows, out / "tuned.json")
    dump(out / "metrics.json", compare(before, after))
    print("Finished", flush=True)


if __name__ == "__main__":
    main()
