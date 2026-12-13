# Halo Speak Out

- Track: ft-hf
- Model: Qwen/Qwen3-4B-Instruct-2507
- Team lead: @MShreyash09
- Branch of the public fork: work

## What changed and why

We used Halo 1.3.0 to train a LoRA adapter to extract complete attention masks and abstain when a passage omits a visibility rule. The Chrome extension renders the structured answer so readers can inspect individual token rows.

## Result

Strict attention-mask accuracy rose from 8.33% to 100% on the 36-record test split. The public artifact check used one H100, BF16, greedy decoding, and seed 42. The five-epoch adapter was trained on the training split only.

## How to reproduce

Inside the public Halo Hopper image, run:

```bash
python benchmark/attention-v1/eval_public.py
```

The evaluator fetches the public dataset and adapter and scores both the pinned base and the trained model. The manifest records the SFT recipe and continuation command. The training recipe expects the prepared train split in train.jsonl.

## What it builds on

[White Circle Halo](https://github.com/whitecircle/halo) and [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507).

## Limits

Labels are pending human review, and some cases share templates. The score measures attention masks. The graph exploration features were outside this benchmark.

## Acknowledgment

- Rules read and accepted by: @MShreyash09, 2026-12-08
