"""Offline check of evaluate.py and report.py: python test_evaluate.py"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from evaluate import evaluate
from run import ROOT
from validate import load_jsonl

ROWS = load_jsonl(ROOT/"pilot_10.jsonl")
GOLD = {row["id"]: json.dumps(row["gold"]) for row in ROWS}
# Replies the base model gave in the first pilot run; every other row answers with prose.
BASE = {
    "pilot_02": '{"kind":"mask","n":4,"focus":1,"visible":[[1,2,3,4]],"quote":"The encoder uses unmasked self-attention, allowing every token to attend to all tokens across the entire sequence."}',
    "pilot_04": '{"kind":"insufficient","reason":"The passage does not specify the attention visibility rules or mask for token interactions."}',
    "pilot_06": '{"kind":"mask","n":7,"focus":4,"visible":[[1,2,3,4],[1,2,3,4],[1,2,3,4],[1,2,3,4],[1,2,3,4],[1,2,3,4],[1,2,3,4]],"quote":"When generating text left to right, each query can access keys at its own index and every prior index, while all subsequent keys are blocked."}',
    "pilot_08": '{"kind":"mask","n":4,"focus":3,"visible":[[1],[1,2],[2,3],[3,4]],"quote":"itself and its immediate predecessor"}',
    "pilot_10": '{"kind":"mask","n":6,"focus":4,"visible":[[1,2,3,4],[2,3,4,5],[3,4,5,6],[4,5,6],[5,6],[6]],"quote":"To reduce quadratic complexity on long documents, our architecture replaces dense self-attention with a fixed-width local sliding window around each token."}',
}


def run(folder, label, seed, answers):
    path = folder/label/f"seed{seed}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    state = dict(signature=dict(dataset="pilot_10.jsonl", dataset_sha256="d", prompt_sha256="p",
                                settings=dict(model="m", temperature=0.0, seed=seed, max_tokens=550)),
                 label=label, model_revision="0"*40, total=len(ROWS), status="running", completed=0, passed=0, results=[])
    evaluate(ROWS, state, path, lambda row: answers.get(row["id"], "I think token 3 sees tokens 1 to 3."))
    return {r["id"]: r for r in state["results"]}


class EvaluateTest(unittest.TestCase):
    def test_failure_modes_fallbacks_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            base = run(folder, "base", 1, BASE)
            run(folder, "base", 2, BASE)
            lora = run(folder, "lora", 1, GOLD)
            run(folder, "lora", 2, GOLD)
            self.assertEqual({k: v["failure"] for k, v in base.items() if k in BASE}, {
                "pilot_02": "single_row_shortcut", "pilot_04": None, "pilot_06": "future_token_leak",
                "pilot_08": "ungrounded_quote", "pilot_10": "hallucinated_mask"})
            self.assertEqual(base["pilot_01"]["failure"], "malformed_json")
            self.assertIs(base["pilot_08"]["quote_verbatim"], False)
            self.assertIsNone(base["pilot_04"]["ui_fallback"])
            self.assertIn("one visibility list per token", base["pilot_02"]["ui_fallback"])
            self.assertTrue(all(r["automatic_pass"] and r["ui_fallback"] is None for r in lora.values()))
            report = subprocess.run([sys.executable, str(ROOT/"report.py"), tmp], capture_output=True,
                                    text=True, encoding="utf8", check=True).stdout
            self.assertIn("| base | 1/10 | 1/10 | 10.0% | ±0.0 pp (1–1/10) | 5.0 | 1.0 | 7.0 |", report)
            self.assertIn("| Δ lora − base | +9 | +9 | +90.0 pp |", report)
            self.assertIn("| insufficient | 2 | 50.0% | 100.0% | +50.0 pp |", report)
            self.assertIn("| malformed_json | 5.0 | 0.0 |", report)


if __name__ == "__main__":
    unittest.main()
