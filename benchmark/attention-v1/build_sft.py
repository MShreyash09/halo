#!/usr/bin/env python3
"""Convert approved dataset rows into Halo chat-format train.jsonl.

Follows the Halo Speak Out field guide:
- Uses the frozen system_prompt.txt byte-for-byte.
- Formats user input as: "Passage: <passage>\nQuestion: <question>"
- Serializes assistant content as JSON of row["gold"].
- Runs validate.py checks before writing output.
- Keeps provenance out of train.jsonl and prints SHA-256 + rule counts for DATASET_CARD.md.

Usage:
  # Dry-test on pilot rows (even before flipping review_decision to approved):
  python build_sft.py --input data/pilot_10.jsonl --system-prompt data/system_prompt.txt \
      --output data/splits/pilot_sft.jsonl --split pilot --include-pending

  # Build official train.jsonl (only split=='train' and review_decision=='approved'):
  python build_sft.py --input data/ledger_rows.jsonl --system-prompt data/system_prompt.txt \
      --output data/splits/train.jsonl --split train
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from validate import check_duplicates_and_leakage, load_jsonl, validate_row


def training_line(row: dict[str, Any], instruction: str) -> str:
    """Convert one approved row into a single Halo SFT JSONL string."""
    prompt = f"Passage: {row['passage']}\nQuestion: {row['question']}"
    messages = [
        {"role": "system", "content": instruction},
        {"role": "user", "content": prompt},
        {"role": "assistant", "content": json.dumps(row["gold"], ensure_ascii=False)},
    ]
    return json.dumps({"messages": messages}, ensure_ascii=False)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Halo chat-format SFT JSONL from reviewed rows.")
    parser.add_argument("--input", required=True, type=Path, help="Input ledger/dataset JSONL file.")
    parser.add_argument("--system-prompt", required=True, type=Path, help="Frozen system_prompt.txt file.")
    parser.add_argument("--output", required=True, type=Path, help="Output SFT JSONL path (e.g. train.jsonl).")
    parser.add_argument("--split", default="train", help="Target split to export (default: train).")
    parser.add_argument(
        "--include-pending",
        action="store_true",
        help="Allow rows whose review_decision is not 'approved' (useful for pilot dry runs only).",
    )
    args = parser.parse_args()

    instruction = args.system_prompt.read_text(encoding="utf-8").strip()
    if not instruction:
        raise SystemExit("ERROR: system_prompt.txt is empty.")

    all_rows = load_jsonl(args.input)

    # Check leakage/duplicates across the entire input file first
    leak_issues = check_duplicates_and_leakage(all_rows)
    if leak_issues:
        for issue in leak_issues:
            print(f"[LEAK/DUP] {issue}")
        raise SystemExit("Aborted: fix duplicate/leakage issues before exporting SFT data.")

    selected: list[dict[str, Any]] = []
    skipped_unapproved = 0
    for row in all_rows:
        if row.get("split") != args.split:
            continue
        decision = str(row.get("review_decision", "")).strip().lower()
        if not args.include_pending and decision != "approved":
            skipped_unapproved += 1
            continue
        selected.append(row)

    if not selected:
        raise SystemExit(
            f"No rows selected for split={args.split!r} "
            f"(skipped_unapproved={skipped_unapproved})."
        )

    errors = 0
    rule_counts: Counter[str] = Counter()
    for row in selected:
        row_errs = validate_row(row)
        if row_errs:
            errors += len(row_errs)
            for err in row_errs:
                print(f"[ERROR] {row.get('id', '<missing>')}: {err}")
        rule_name = (row.get("rule_meta") or {}).get("rule") or row["gold"].get("kind", "unknown")
        rule_counts[rule_name] += 1

    if errors:
        raise SystemExit(f"Aborted: {errors} validation error(s) found in selected rows.")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="\n") as out:
        for row in selected:
            out.write(training_line(row, instruction) + "\n")

    print(f"Wrote {len(selected)} rows to {args.output} (skipped unapproved: {skipped_unapproved})")
    print("Counts by rule:", dict(sorted(rule_counts.items())))
    print(f"system_prompt SHA-256 : {sha256_file(args.system_prompt)}")
    print(f"{args.output.name} SHA-256 : {sha256_file(args.output)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
