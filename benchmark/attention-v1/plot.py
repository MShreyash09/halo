"""Draw each test item's predicted mask against the gold mask from one run file: python plot.py RUN_JSON"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch, Rectangle

from evaluate import classify, judge
from run import ROOT
from validate import load_jsonl

TEXT, MUTED, GRID = "#191919", "#666666", "#d9d9d9"
VISIBLE, CRITICAL, GOOD = "#137a68", "#dc3c3d", "#006c10"
STYLE = {  # cell state -> (face, edge, hatch, glyph)
    "visible": (VISIBLE, "white", None, ""),
    "blocked": ("white", GRID, None, ""),
    "leaked": (CRITICAL, "white", None, "×"),
    "missed": ("white", CRITICAL, "////", ""),
}
LEGEND = {"visible": "Visible, correct", "blocked": "Blocked, correct",
          "leaked": "Model attends where gold blocks", "missed": "Gold attends where model blocks"}


def rows_of(spec):
    visible = spec.get("visible") if isinstance(spec, dict) and spec.get("kind") == "mask" else None
    return [set(r) if isinstance(r, list) else set() for r in visible] if isinstance(visible, list) else []


def panel(ax, row, raw, size):
    parsed, errors, passed = judge(raw, row)
    gold, model = rows_of(row["gold"]), rows_of(parsed)
    rule = row["rule_meta"]["rule"] + (f" w={row['rule_meta']['width']}" if "width" in row["rule_meta"] else "")
    ax.set_title(f"{row['id']} · {rule}", fontsize=9, color=TEXT, loc="left", pad=16)
    verdict = "✓ pass" if passed else "✗ " + classify(parsed, errors, row).replace("_", " ")
    ax.text(0, 1.02, verdict, transform=ax.transAxes, fontsize=8, color=GOOD if passed else TEXT, va="bottom")
    ax.set_axis_off()
    ax.set_xlim(-0.6, size + 1.9)
    ax.set_ylim(-0.2, size + 0.6)
    ax.set_aspect("equal")
    if not gold and not model:
        message = "Abstained correctly" if passed else "Unparseable reply"
        ax.text(0.5, 0.5, message, ha="center", va="center", fontsize=9, color=MUTED, transform=ax.transAxes)
        return
    n = max(len(gold), len(model), max((k for r in model for k in r if isinstance(k, int)), default=0))
    focus = row["gold"].get("focus")
    for i in range(1, n + 1):
        g = gold[i - 1] if i <= len(gold) else set()
        m = model[i - 1] if i <= len(model) else set()
        for j in range(1, n + 1):
            state = ("visible" if j in m else "missed") if j in g else ("leaked" if j in m else "blocked")
            face, edge, hatch, glyph = STYLE[state]
            ax.add_patch(Rectangle((j - 1, size - i), 0.9, 0.9, facecolor=face, edgecolor=edge, hatch=hatch, lw=1.2))
            if glyph:
                ax.text(j - 0.55, size - i + 0.45, glyph, ha="center", va="center", fontsize=8, color="white")
        ax.text(-0.25, size - i + 0.45, str(i), ha="right", va="center", fontsize=7,
                color=TEXT if i == focus else MUTED, fontweight="bold" if i == focus else "normal")
        if gold and i > len(model) and model:
            ax.text(n + 0.1, size - i + 0.45, "row missing", va="center", fontsize=6.5, color=MUTED)
    for j in range(1, n + 1):
        ax.text(j - 0.55, size + 0.1, str(j), ha="center", va="bottom", fontsize=7, color=MUTED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--data", type=Path, default=ROOT/"pilot_10.jsonl")
    parser.add_argument("--out", type=Path, help="Default: the run file with .png")
    args = parser.parse_args()
    state = json.loads(args.run.read_text(encoding="utf8"))
    rows = {row["id"]: row for row in load_jsonl(args.data)}
    results = state["results"]
    cols = 5
    size = max(row["gold"].get("n", 2) for row in rows.values())
    fig, axes = plt.subplots(-(-len(results) // cols), cols, figsize=(2.9 * cols, 3.6 * -(-len(results) // cols)),
                             gridspec_kw=dict(hspace=0.45))
    for ax in axes.flat[len(results):]:
        ax.set_axis_off()
    passed = 0
    for ax, item in zip(axes.flat, results):
        panel(ax, rows[item["id"]], item["raw"], size)
        passed += judge(item["raw"], rows[item["id"]])[2]
    settings = state["signature"]["settings"]
    fig.suptitle(f"{state.get('label', 'base')} model vs gold mask: {passed}/{len(results)} pass",
                 x=0.02, y=0.995, ha="left", fontsize=13, color=TEXT, fontweight="bold")
    fig.text(0.02, 0.945, f"{settings['model']} · temperature {settings['temperature']} · seed {settings['seed']} · "
             "rows are the query token (focus in bold), columns the key positions it may attend to",
             fontsize=8.5, color=MUTED)
    fig.legend(handles=[Patch(facecolor=STYLE[k][0], edgecolor=STYLE[k][1], hatch=STYLE[k][2], label=v)
                        for k, v in LEGEND.items()], loc="lower center", ncol=4, frameon=False, fontsize=8.5)
    fig.subplots_adjust(left=0.02, right=0.99, top=0.86, bottom=0.08, wspace=0.12)
    out = args.out or args.run.with_suffix(".png")
    fig.savefig(out, dpi=200, facecolor="white")
    print(out)


if __name__ == "__main__":
    main()
