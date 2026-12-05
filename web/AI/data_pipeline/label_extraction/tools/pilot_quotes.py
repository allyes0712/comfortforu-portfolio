"""Run ten synthetic, unattributed Quotes through both extraction flows."""
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
import time

PIPELINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PIPELINE))

from common.ollama_inference import OllamaTextGenerator
from label_extraction import (
    QUOTE_PROMPT_VERSION, extract_quote_case_situation, extract_quote_embedding_profile,
)

SAMPLES = [
    "쉬는 동안에도 당신이 쌓아 온 실력과 성실함은 그대로 남아 있다.",
    "완벽한 준비를 기다리다 놓치기보다, 서툰 시도 하나로 배움을 시작해 보자.",
    "오늘 눈에 띄는 성과가 없어도, 꾸준히 이어 온 연습은 조금씩 쌓이고 있다.",
    "같은 벽에 계속 부딪힌다면 목적지를 버리기 전에 가는 방법부터 바꾸어 보자.",
    "불합격이라는 결과가 당신이라는 사람 전체에 대한 평가일 수는 없다.",
    "믿었던 사람에게 외면당하고 마음이 아픈 것은 유난스러운 일이 아니다.",
    "앞이 보이지 않는 시기에도, 지금과 다른 날이 찾아올 가능성은 남아 있다.",
    "실수한 뒤 밤새 자책하는 사람은 당신만이 아니다. 비슷한 마음을 아는 이들이 있다.",
    "빚을 갚는 계획은 남에게 보이고 싶은 생활보다 실제로 쓸 수 있는 돈에서 시작해야 한다.",
    "가족을 돌보는 책임이 한 사람의 희생으로만 이어지지 않도록 서로의 몫을 나누자.",
]


class Recorder:
    def __init__(self, config):
        self.model = OllamaTextGenerator(config)
        self.calls = []

    def generate(self, prompt, **kwargs):
        start = time.monotonic()
        record = {"prompt": prompt, "options": kwargs}
        try:
            record["response"] = self.model.generate(prompt, **kwargs)
            return record["response"]
        except Exception as error:
            record["error"] = str(error)
            raise
        finally:
            record["seconds"] = round(time.monotonic() - start, 2)
            self.calls.append(record)


def main():
    config = json.loads((PIPELINE / "configs/gemma4.json").read_text(encoding="utf-8"))["models"]["analysis"]
    # The expanded Korean Situation guide needs more context than the default 4096.
    config = {**config, "num_ctx": 8192}
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output = PIPELINE.parent / "data/experiments" / f"{QUOTE_PROMPT_VERSION}_pilot10_{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    (output / "run_config.json").write_text(json.dumps({
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": config, "prompt_version": QUOTE_PROMPT_VERSION, "seed": 3407,
        "input_kind": "synthetic unattributed test phrases, not production Quotes",
        "samples": SAMPLES,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OUTPUT={output}", flush=True)
    recorder = Recorder(config)
    rows = []
    for index, quote in enumerate(SAMPLES, 1):
        recorder.calls = []
        print(f"[{index}/10] case + situation", flush=True)
        labels, label_validation = extract_quote_case_situation(recorder, quote, seed=3407 + index * 10000)
        print(f"[{index}/10] behavior + solution + embedding case", flush=True)
        profile, profile_validation = extract_quote_embedding_profile(recorder, quote, seed=8407 + index * 10000)
        row = {"id": index, "quote": quote, "labels": labels, "profile": profile,
               "label_validation": label_validation, "profile_validation": profile_validation,
               "calls": recorder.calls, "prompt_version": QUOTE_PROMPT_VERSION}
        rows.append(row)
        with (output / "results.jsonl").open("a", encoding="utf-8") as target:
            target.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(json.dumps({"id": index, "labels": labels, "profile": profile}, ensure_ascii=False), flush=True)
    report = ["# Quote pilot: 10 synthetic test phrases", "",
              f"Model: {config['name_or_path']} / prompt: {QUOTE_PROMPT_VERSION}",
              "", "Emotion is not extracted. JSON validity does not establish semantic correctness.", ""]
    for row in rows:
        report += [f"## {row['id']}", "", row["quote"], "", "```json",
                   json.dumps({"labels": row["labels"], "profile": row["profile"]}, ensure_ascii=False, indent=2), "```", ""]
    (output / "review.md").write_text("\n".join(report), encoding="utf-8")
    print(f"DONE {output}", flush=True)


if __name__ == "__main__":
    main()
