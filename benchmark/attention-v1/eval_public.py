"""Score the public base and LoRA adapter on the 36 held-out attention cases."""
import argparse
import json
from pathlib import Path

import torch
from huggingface_hub import hf_hub_download
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

from run import MODEL, score

BASE_REVISION = "cdbee75f17c01a7cc42f958dc650907174af0554"
ADAPTER = "shreyash2026/halo-speakout-qwen3-4b-lora"
DATASET = "shreyash2026/attention-mask"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, default=Path("attention-evaluation.json"))
    args = parser.parse_args()
    torch.manual_seed(args.seed)
    path = hf_hub_download(DATASET, "attention_mask_dataset.jsonl", repo_type="dataset", token=False)
    with open(path, encoding="utf-8-sig") as source:
        rows = [row for row in map(json.loads, source) if row["split"] == "test"]
    if len(rows) != 36 or len({row["id"] for row in rows}) != 36:
        raise ValueError("Expected 36 distinct test records.")
    prompt = Path(__file__).with_name("prompt.txt").read_text(encoding="utf-8").strip()
    tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=BASE_REVISION, padding_side="left")
    model = AutoModelForCausalLM.from_pretrained(MODEL, revision=BASE_REVISION,
                                                 dtype=torch.bfloat16, device_map={"": "cuda:0"}).eval()
    chats = [tokenizer.apply_chat_template([
        {"role": "system", "content": prompt},
        {"role": "user", "content": "Passage: " + row["passage"] + "\nQuestion: " + row["question"]},
    ], tokenize=False, add_generation_prompt=True) for row in rows]
    for mode in ("base", "adapter"):
        if mode == "adapter":
            model = PeftModel.from_pretrained(model, ADAPTER, token=False).eval()
        for start in range(0, len(rows), 8):
            batch = tokenizer(chats[start:start + 8], padding=True, return_tensors="pt",
                              add_special_tokens=False).to("cuda")
            with torch.inference_mode():
                tokens = model.generate(**batch, do_sample=False, max_new_tokens=550)
            predictions = tokenizer.batch_decode(tokens[:, batch.input_ids.shape[1]:], skip_special_tokens=True)
            for row, raw in zip(rows[start:start + 8], predictions, strict=True):
                row[mode] = {"raw": raw, "passed": score(raw, row)}
        print(f"{mode}: {sum(row[mode]['passed'] for row in rows)}/{len(rows)}", flush=True)
    args.output.write_text(json.dumps({"seed": args.seed, "rows": rows}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
