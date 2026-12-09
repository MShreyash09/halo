"""Print the SUBMISSION.md result tables from runs/<test set>/<label>/seed*.json. Label `base` is the baseline."""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import mean


def load(folder):
    groups = {}
    for path in sorted(folder.glob("*/seed*.json")):
        state = json.loads(path.read_text(encoding="utf8"))
        if state["status"] != "complete":
            raise SystemExit(f"{path} is {state['status']}: finish it with the same evaluate.py command.")
        groups.setdefault(path.parent.name, {})[state["signature"]["settings"]["seed"]] = state
    if "base" not in groups:
        raise SystemExit(f"No base runs under {folder}.")
    contracts = {(s["signature"]["dataset_sha256"], s["signature"]["prompt_sha256"], s["signature"]["settings"]["temperature"],
                  s["signature"]["settings"]["max_tokens"]) for runs in groups.values() for s in runs.values()}
    if len(contracts) != 1:
        raise SystemExit("Runs differ in test set, prompt or decoding settings; they cannot share one table.")
    return dict(base=groups.pop("base"), **groups)


def pct(x):
    return f"{100*x:.1f}%"


def pp(x):
    return f"{100*x:+.1f} pp"


def stats(runs):
    total = next(iter(runs.values()))["total"]
    passed = {seed: s["passed"] for seed, s in runs.items()}
    results = [r for s in runs.values() for r in s["results"]]
    per_run = lambda count: count / len(runs)
    return dict(
        total=total, passed=passed, acc=mean(p / total for p in passed.values()),
        lo=min(passed.values()), hi=max(passed.values()),
        malformed=per_run(sum(r["failure"] == "malformed_json" for r in results)),
        quotes=per_run(sum(r["quote_verbatim"] is False for r in results)),
        fallbacks=per_run(sum(r["ui_fallback"] is not None for r in results)),
        latency=mean(r["latency_s"] for r in results),
        rules={rule: mean(r["automatic_pass"] for r in results if r["rule"] == rule)
               for rule in sorted({r["rule"] for r in results})},
        rule_n=Counter(r["rule"] for r in next(iter(runs.values()))["results"]),
        failures=Counter(r["failure"] for r in results if r["failure"]), runs=len(runs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="For example runs/test_36")
    groups = load(parser.parse_args().folder)
    table = {label: stats(runs) for label, runs in groups.items()}
    base, seeds = table["base"], sorted(groups["base"])
    sig = next(iter(groups["base"].values()))["signature"]
    out = [f"## Frozen evaluation header\n",
           f"- Test set: {sig['dataset']}, N = {base['total']} (dataset_sha256 `{sig['dataset_sha256']}`)",
           f"- Prompt: prompt_sha256 `{sig['prompt_sha256']}`",
           f"- Decoding: temperature {sig['settings']['temperature']}, max_tokens {sig['settings']['max_tokens']}"]
    for label, runs in groups.items():
        first = next(iter(runs.values()))
        out.append(f"- {label}: {first['signature']['settings']['model']} ({first['model_revision']}), "
                   f"seeds {sorted(runs)}")
    head = ["Model", *(f"Seed {s}" for s in seeds), "Mean accuracy", "Spread (min–max)",
            "Malformed JSON", "Unsupported quotes", "UI fallbacks", "Mean latency (s/item)"]
    out += ["\n## Overall summary\n", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for label, t in table.items():
        n = t["total"]
        out.append(f"| {label} | " + " | ".join(f"{t['passed'][s]}/{n}" if s in t["passed"] else "—" for s in seeds)
                   + f" | {pct(t['acc'])} | ±{50*(t['hi']-t['lo'])/n:.1f} pp ({t['lo']}–{t['hi']}/{n}) | "
                   f"{t['malformed']:.1f} | {t['quotes']:.1f} | {t['fallbacks']:.1f} | {t['latency']:.2f} s |")
    for label, t in table.items():
        if label != "base":
            out.append(f"| Δ {label} − base | " + " | ".join(
                f"{t['passed'][s]-base['passed'][s]:+d}" if s in t["passed"] else "—" for s in seeds)
                + f" | {pp(t['acc']-base['acc'])} | — | {t['malformed']-base['malformed']:+.1f} | "
                f"{t['quotes']-base['quotes']:+.1f} | {t['fallbacks']-base['fallbacks']:+.1f} | {t['latency']-base['latency']:+.2f} s |")
    out.append("\nError counts are per run, averaged over seeds.")
    others = [label for label in table if label != "base"]
    head = ["Attention rule", "Count (n)", "base mean", *(f"{l} mean" for l in others), *(f"Gain {l} (Δ)" for l in others)]
    out += ["\n## Accuracy by attention rule\n", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for rule in base["rules"]:
        out.append(f"| {rule} | {base['rule_n'][rule]} | {pct(base['rules'][rule])} | "
                   + " | ".join([*(pct(table[l]['rules'][rule]) for l in others),
                                 *(pp(table[l]['rules'][rule]-base['rules'][rule]) for l in others)]) + " |")
    out.append(f"| Overall | {base['total']} | {pct(base['acc'])} | "
               + " | ".join([*(pct(table[l]['acc']) for l in others), *(pp(table[l]['acc']-base['acc']) for l in others)]) + " |")
    kinds = sorted(set().union(*(t["failures"] for t in table.values())), key=lambda k: -base["failures"][k])
    out += ["\n## Failure modes (per run, averaged over seeds)\n", "| Failure | " + " | ".join(table) + " |",
            "|" + "---|" * (len(table) + 1)]
    out += [f"| {k} | " + " | ".join(f"{t['failures'][k]/t['runs']:.1f}" for t in table.values()) + " |" for k in kinds]
    sys.stdout.reconfigure(encoding="utf8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
