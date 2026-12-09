#!/usr/bin/env python3
"""Validator and unit tests for Halo Speak Out dataset rows.

Checks:
1. Structural schema for "mask" and "insufficient" outputs (1-based indexing, n in 2..8).
2. Verbatim quote grounding inside the passage.
3. Deterministic reference visibility checks (causal, bidirectional, left window, insufficient).
4. Normalized whitespace/case duplicate detection and source_id cross-split leakage checks.
5. Built-in positive & negative unit tests (--self-test).

Usage:
  python validate.py --self-test
  python validate.py data/pilot_10.jsonl
  python validate.py data/splits/train_raw.jsonl data/splits/dev_eval.jsonl data/splits/test_eval.jsonl
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unittest
from collections import defaultdict
from pathlib import Path
from typing import Any

MASK_KEYS = {"kind", "n", "focus", "visible", "quote"}
INSUFFICIENT_KEYS = {"kind", "reason"}
VALID_KINDS = {"mask", "insufficient"}


def is_strict_int(val: Any) -> bool:
    """Return True only for actual integers (excludes booleans)."""
    return isinstance(val, int) and not isinstance(val, bool)


def normalize_text(text: str) -> str:
    """Lowercase and collapse whitespace for duplicate detection."""
    return re.sub(r"\s+", " ", text.strip().lower())


def expected_visible(n: int, rule_meta: dict[str, Any]) -> list[list[int]]:
    """Compute reference 1-based visibility matrix from rule metadata (kept outside model input)."""
    rule = rule_meta.get("rule")
    if rule == "causal":
        return [list(range(1, i + 1)) for i in range(1, n + 1)]
    if rule == "bidirectional":
        full = list(range(1, n + 1))
        return [list(full) for _ in range(1, n + 1)]
    if rule == "windowed_left":
        width = rule_meta.get("width")
        include_self = rule_meta.get("include_self", True)
        if not is_strict_int(width) or width < 1:
            raise ValueError(f"Invalid window width: {width!r}")
        if include_self:
            return [list(range(max(1, i - width + 1), i + 1)) for i in range(1, n + 1)]
        return [list(range(max(1, i - width), i)) for i in range(1, n + 1)]
    raise ValueError(f"Unsupported rule_meta rule: {rule!r}")


def validate_spec(
    spec: Any,
    passage: str,
    rule_meta: dict[str, Any] | None = None,
) -> list[str]:
    """Validate a single model prediction or gold JSON specification.

    Returns a list of error strings (empty list means valid).
    """
    errors: list[str] = []

    if not isinstance(spec, dict):
        return ["Specification must be a JSON object."]

    kind = spec.get("kind")
    if kind not in VALID_KINDS:
        return [f"Unknown or missing kind: {kind!r}. Expected one of {sorted(VALID_KINDS)}."]

    if kind == "mask":
        extra_keys = set(spec.keys()) - MASK_KEYS
        missing_keys = MASK_KEYS - set(spec.keys())
        if missing_keys:
            errors.append(f"Missing required mask keys: {sorted(missing_keys)}.")
        if extra_keys:
            errors.append(f"Unexpected extra keys for mask: {sorted(extra_keys)}.")

        n = spec.get("n")
        focus = spec.get("focus")
        visible = spec.get("visible")
        quote = spec.get("quote")

        if not is_strict_int(n) or not (2 <= n <= 8):
            errors.append(f"Field 'n' must be an integer in 2..8, got {n!r}.")
            n_valid = False
        else:
            n_valid = True

        if not is_strict_int(focus) or (n_valid and not (1 <= focus <= n)):
            errors.append(f"Field 'focus' must be an integer in 1..{n}, got {focus!r}.")

        if not isinstance(visible, list):
            errors.append("Field 'visible' must be a list of lists.")
        elif n_valid:
            if len(visible) != n:
                errors.append(f"Field 'visible' must have exactly {n} rows, got {len(visible)}.")
            for idx, row in enumerate(visible, start=1):
                if not isinstance(row, list):
                    errors.append(f"visible[{idx - 1}] (token {idx}) must be a list.")
                    continue
                if not all(is_strict_int(pos) for pos in row):
                    errors.append(f"visible[{idx - 1}] (token {idx}) must contain only integers.")
                    continue
                if any(pos < 1 or pos > n for pos in row):
                    errors.append(
                        f"visible[{idx - 1}] (token {idx}) has out-of-bounds positions for 1..{n}: {row}."
                    )
                if row != sorted(set(row)):
                    errors.append(
                        f"visible[{idx - 1}] (token {idx}) must be sorted and unique: {row}."
                    )

        if not isinstance(quote, str) or not quote.strip():
            errors.append("Field 'quote' must be a non-empty string.")
        elif quote not in passage:
            errors.append(f"Quote does not occur verbatim in passage: {quote!r}.")

    elif kind == "insufficient":
        extra_keys = set(spec.keys()) - INSUFFICIENT_KEYS
        missing_keys = INSUFFICIENT_KEYS - set(spec.keys())
        if missing_keys:
            errors.append(f"Missing required insufficient keys: {sorted(missing_keys)}.")
        if extra_keys:
            errors.append(
                f"Insufficient spec must omit mask fields and extra keys; found {sorted(extra_keys)}."
            )
        reason = spec.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            errors.append("Field 'reason' must be a non-empty string.")

    # Reference semantic verification (when rule_meta is provided outside model input)
    if rule_meta is not None:
        rule = rule_meta.get("rule")
        if rule == "insufficient":
            if kind != "insufficient":
                errors.append(
                    "Rule is absent ('insufficient'), so returning a mask grid is invalid."
                )
        elif rule in {"causal", "bidirectional", "windowed_left"}:
            if kind != "mask":
                errors.append(f"Expected kind='mask' for rule {rule!r}, got {kind!r}.")
            elif not errors:
                ref = expected_visible(spec["n"], rule_meta)
                for idx, (got_row, ref_row) in enumerate(zip(spec["visible"], ref), start=1):
                    if got_row != ref_row:
                        errors.append(
                            f"Row {idx} mismatch for rule {rule!r}: got {got_row}, expected {ref_row}."
                        )
        else:
            errors.append(f"Unknown rule_meta rule: {rule!r}.")

    return errors


def validate_row(row: dict[str, Any]) -> list[str]:
    """Validate a full dataset row containing provenance, passage, question, and gold."""
    errors: list[str] = []
    for req in ("id", "source_id", "passage", "question", "gold"):
        if req not in row or (isinstance(row[req], str) and not row[req].strip()):
            errors.append(f"Missing or empty required row field: {req!r}.")
    if errors:
        return errors

    errors.extend(
        validate_spec(
            spec=row["gold"],
            passage=row["passage"],
            rule_meta=row.get("rule_meta"),
        )
    )
    return errors


def check_duplicates_and_leakage(rows: list[dict[str, Any]]) -> list[str]:
    """Detect exact ID collisions, normalized duplicate passages/questions, and source_id leakage."""
    issues: list[str] = []
    seen_ids: dict[str, str] = {}
    seen_pq: dict[tuple[str, str], str] = {}
    passage_splits: dict[str, set[str]] = defaultdict(set)
    source_splits: dict[str, set[str]] = defaultdict(set)

    for row in rows:
        row_id = str(row.get("id", "<missing>"))
        split = str(row.get("split", "unknown"))
        source_id = str(row.get("source_id", ""))
        norm_p = normalize_text(str(row.get("passage", "")))
        norm_q = normalize_text(str(row.get("question", "")))

        if row_id in seen_ids:
            issues.append(f"Duplicate row id {row_id!r} (already seen in split {seen_ids[row_id]!r}).")
        seen_ids[row_id] = split

        pq_key = (norm_p, norm_q)
        if pq_key in seen_pq:
            issues.append(
                f"Duplicate normalized (passage, question): {row_id!r} matches {seen_pq[pq_key]!r}."
            )
        else:
            seen_pq[pq_key] = row_id

        if norm_p:
            passage_splits[norm_p].add(split)
        if source_id:
            source_splits[source_id].add(split)

    for source_id, splits in sorted(source_splits.items()):
        if len(splits) > 1:
            issues.append(f"Source-family leakage: source_id {source_id!r} appears in splits {sorted(splits)}.")

    for norm_p, splits in passage_splits.items():
        if len(splits) > 1:
            preview = norm_p[:60] + ("..." if len(norm_p) > 60 else "")
            issues.append(f"Cross-split duplicate passage in {sorted(splits)}: {preview!r}")

    return issues


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                rows.append(json.loads(stripped))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{lineno}: invalid JSON: {exc}") from exc
    return rows


class ValidatorSelfTests(unittest.TestCase):
    """Positive and negative tests required by the Halo Speak Out field guide."""

    def test_positive_causal_n4_focus3(self) -> None:
        passage = "Each token may attend to itself and all earlier tokens."
        spec = {
            "kind": "mask",
            "n": 4,
            "focus": 3,
            "visible": [[1], [1, 2], [1, 2, 3], [1, 2, 3, 4]],
            "quote": "itself and all earlier tokens",
        }
        self.assertEqual(spec["visible"][2], [1, 2, 3])
        self.assertEqual(validate_spec(spec, passage, {"rule": "causal"}), [])

    def test_positive_left_window_n4_w2(self) -> None:
        passage = "Each token can attend to itself and only its immediate predecessor."
        spec = {
            "kind": "mask",
            "n": 4,
            "focus": 3,
            "visible": [[1], [1, 2], [2, 3], [3, 4]],
            "quote": "itself and only its immediate predecessor",
        }
        self.assertEqual(spec["visible"][2], [2, 3])
        self.assertEqual(
            validate_spec(spec, passage, {"rule": "windowed_left", "width": 2, "include_self": True}),
            [],
        )

    def test_positive_missing_rule_insufficient(self) -> None:
        passage = "Our model uses attention."
        spec = {
            "kind": "insufficient",
            "reason": "The passage does not specify the attention mask.",
        }
        self.assertEqual(validate_spec(spec, passage, {"rule": "insufficient"}), [])

    def test_negative_injected_future_token(self) -> None:
        passage = "Each token may attend to itself and all earlier tokens."
        spec = {
            "kind": "mask",
            "n": 4,
            "focus": 3,
            "visible": [[1], [1, 2], [1, 2, 3, 4], [1, 2, 3, 4]],  # future token 4 leaked into row 3
            "quote": "itself and all earlier tokens",
        }
        errors = validate_spec(spec, passage, {"rule": "causal"})
        self.assertTrue(any("Row 3 mismatch" in e for e in errors), errors)

    def test_negative_fabricated_quote(self) -> None:
        passage = "Each token may attend to itself and all earlier tokens."
        spec = {
            "kind": "mask",
            "n": 4,
            "focus": 3,
            "visible": [[1], [1, 2], [1, 2, 3], [1, 2, 3, 4]],
            "quote": "strictly causal lower triangular mask",  # not in passage
        }
        errors = validate_spec(spec, passage, {"rule": "causal"})
        self.assertTrue(any("verbatim" in e for e in errors), errors)

    def test_negative_grid_for_missing_rule(self) -> None:
        passage = "Our model uses attention."
        spec = {
            "kind": "mask",
            "n": 4,
            "focus": 3,
            "visible": [[1], [1, 2], [1, 2, 3], [1, 2, 3, 4]],
            "quote": "Our model uses attention.",
        }
        errors = validate_spec(spec, passage, {"rule": "insufficient"})
        self.assertTrue(any("insufficient" in e for e in errors), errors)

    def test_negative_insufficient_with_extra_visible_field(self) -> None:
        passage = "Our model uses attention."
        spec = {
            "kind": "insufficient",
            "reason": "No masking rule is given.",
            "visible": [],
        }
        errors = validate_spec(spec, passage, {"rule": "insufficient"})
        self.assertTrue(any("omit mask fields" in e for e in errors), errors)

    def test_negative_cross_split_source_leakage(self) -> None:
        rows = [
            {
                "id": "r1",
                "source_id": "fam_01",
                "split": "train",
                "passage": "Each token attends to itself and earlier tokens.",
                "question": "For 4 tokens, what can token 3 see?",
                "gold": {"kind": "mask", "n": 4, "focus": 3, "visible": [[1], [1, 2], [1, 2, 3], [1, 2, 3, 4]], "quote": "itself and earlier tokens"},
            },
            {
                "id": "r2",
                "source_id": "fam_01",
                "split": "test",
                "passage": "Tokens attend to themselves and earlier tokens.",
                "question": "For 5 tokens, what can token 4 see?",
                "gold": {"kind": "mask", "n": 5, "focus": 4, "visible": [[1], [1, 2], [1, 2, 3], [1, 2, 3, 4], [1, 2, 3, 4, 5]], "quote": "themselves and earlier tokens"},
            },
        ]
        issues = check_duplicates_and_leakage(rows)
        self.assertTrue(any("Source-family leakage" in i for i in issues), issues)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Halo Speak Out dataset JSONL files.")
    parser.add_argument("files", nargs="*", type=Path, help="One or more JSONL files to validate.")
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run built-in positive and negative unit tests.",
    )
    args = parser.parse_args()

    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(ValidatorSelfTests)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        if not result.wasSuccessful():
            return 1
        if not args.files:
            return 0

    if not args.files:
        parser.error("Provide at least one JSONL file or pass --self-test.")

    all_rows: list[dict[str, Any]] = []
    total_errors = 0

    for path in args.files:
        rows = load_jsonl(path)
        print(f"Validating {path} ({len(rows)} rows)...")
        for row in rows:
            row_id = row.get("id", "<missing>")
            errs = validate_row(row)
            if errs:
                total_errors += len(errs)
                for err in errs:
                    print(f"  [ERROR] {path.name} :: {row_id}: {err}")
        all_rows.extend(rows)

    dup_issues = check_duplicates_and_leakage(all_rows)
    for issue in dup_issues:
        total_errors += 1
        print(f"  [LEAK/DUP] {issue}")

    if total_errors:
        print(f"\nFAILED with {total_errors} issue(s) across {len(all_rows)} rows.")
        return 1

    print(f"\nPASSED: {len(all_rows)} rows valid with 0 structural, semantic, or leakage issues.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
