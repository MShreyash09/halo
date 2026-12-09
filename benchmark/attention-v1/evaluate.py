"""Score one model at one seed on an attention-mask test set. Repeat the command to resume."""
import argparse
import getpass
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from run import MODEL, ROOT, score
from validate import check_duplicates_and_leakage, load_jsonl, validate_row, validate_spec

SERVER = ROOT.parents[1]/"backend"/"server.mjs"
# The extension's own check decides whether the reader falls back to the raw reply.
UI_CHECK = """import {diagram} from %s;
let s=""; for await (const c of process.stdin) s+=c;
console.log(JSON.stringify(JSON.parse(s).map(([raw,p])=>{try{diagram(raw,p);return null}catch(e){return e.message}})));"""


def save(path, state):
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(state, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def judge(raw, row):
    """Return (parsed reply or None, validation errors, automatic pass) for one model reply."""
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return None, ["Invalid JSON."], False
    if not isinstance(parsed, dict) or not isinstance(parsed.get("kind"), str):
        return parsed, ["Expected an object with a string kind."], False
    errors = validate_spec(parsed, row["passage"], row["rule_meta"])
    for key in ("n", "focus"):
        if key in row["gold"] and parsed.get(key) != row["gold"][key]:
            errors.append(f"{key} differs from the expected value.")
    return parsed, errors, not errors and score(raw, row)


def classify(parsed, errors, row):
    """Primary failure mode of a failed prediction, first match wins."""
    gold = row["gold"]
    if not isinstance(parsed, dict) or parsed.get("kind") not in ("mask", "insufficient"):
        return "malformed_json"
    if gold["kind"] == "insufficient":
        return "hallucinated_mask" if parsed["kind"] == "mask" else "schema_error"
    if parsed["kind"] == "insufficient":
        return "false_abstention"
    visible, n = parsed.get("visible"), parsed.get("n")
    if isinstance(visible, list) and len(visible) == 1 and n != 1:
        return "single_row_shortcut"
    quote = parsed.get("quote")
    if not isinstance(quote, str) or not quote.strip() or quote not in row["passage"]:
        return "ungrounded_quote"
    if row["rule_meta"]["rule"] != "bidirectional" and isinstance(visible, list) and any(
            isinstance(keys, list) and any(isinstance(k, int) and k > i for k in keys)
            for i, keys in enumerate(visible, start=1)):
        return "future_token_leak"
    if any(key in gold and parsed.get(key) != gold[key] for key in ("n", "focus")):
        return "wrong_n_or_focus"
    if any(e.startswith("Row ") for e in errors):
        return "row_logic_error"
    return "schema_error"


def ui_fallbacks(pairs):
    """For each (raw, passage), the reader's fallback reason, or None when it draws the diagram."""
    result = subprocess.run(["node", "--input-type=module", "-e", UI_CHECK % json.dumps(SERVER.as_uri())],
                            input=json.dumps(pairs), capture_output=True, text=True, encoding="utf8", check=True)
    return json.loads(result.stdout)


def evaluate(rows, state, path, predict):
    done = {item["id"] for item in state["results"]}
    for row in rows:
        if row["id"] in done:
            continue
        start = time.perf_counter()
        try:
            raw = predict(row)
        except (HTTPError, URLError, OSError, KeyError, IndexError, TypeError, ValueError) as exc:
            status = exc.code if isinstance(exc, HTTPError) else None
            state.update(status="paused", interruption={"id":row["id"], "http_status":status,
                         "error_type":type(exc).__name__})
            save(path, state)
            raise SystemExit(f"Paused at {row['id']} ({status or type(exc).__name__}). Resume with the same command.") from None
        latency = time.perf_counter() - start
        parsed, errors, passed = judge(raw, row)
        quote = parsed.get("quote") if isinstance(parsed, dict) and parsed.get("kind") == "mask" else None
        state["results"].append(dict(
            id=row["id"], rule=row["rule_meta"]["rule"], raw=raw, prediction=parsed,
            automatic_pass=passed, failure=None if passed else classify(parsed, errors, row),
            quote_verbatim=None if quote is None else isinstance(quote, str) and bool(quote.strip()) and quote in row["passage"],
            latency_s=round(latency, 3), validation_errors=errors))
        state.update(status="running", interruption=None, completed=len(state["results"]),
                     passed=sum(item["automatic_pass"] for item in state["results"]))
        save(path, state)
        print(f"{row['id']}: {'pass' if passed else 'fail'} ({state['completed']}/{len(rows)})", flush=True)
    passages = {row["id"]: row["passage"] for row in rows}
    for item, reason in zip(state["results"], ui_fallbacks([[r["raw"], passages[r["id"]]] for r in state["results"]])):
        item["ui_fallback"] = reason
    state.update(status="complete", accuracy=state["passed"]/len(rows))
    save(path, state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT/"pilot_10.jsonl", help="Test set JSONL")
    parser.add_argument("--label", default="base", help="Run group in the report, e.g. base or lora")
    parser.add_argument("--model", default=MODEL, help="Model name the endpoint serves (the adapter name for LoRA)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--output", type=Path, help="Default: runs/<data>/<label>/seed<seed>.json")
    parser.add_argument("--check", action="store_true", help="Validate inputs without inference")
    args = parser.parse_args()
    dataset = args.data.resolve()
    rows = load_jsonl(dataset)
    errors = check_duplicates_and_leakage(rows)
    for row in rows:
        errors.extend(validate_row(row))
        if "rule_meta" not in row:
            errors.append(f"{row['id']}: missing rule_meta.")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Validated {len(rows)} rows from {dataset.name}.")
    if args.check:
        return
    prompt = (ROOT/"prompt.txt").read_text(encoding="utf8").strip()
    settings = dict(model=args.model, temperature=args.temperature, seed=args.seed, max_tokens=550)
    signature = dict(dataset=dataset.name, dataset_sha256=hashlib.sha256(dataset.read_bytes()).hexdigest(),
                     prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(), settings=settings)
    path = (args.output or ROOT/"runs"/dataset.stem/args.label/f"seed{args.seed}.json").resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(path)+".lock", timeout=0)) as lock:
        try:
            lock.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError:
            raise SystemExit("Another process is using this results file.") from None
        state = json.loads(path.read_text(encoding="utf8")) if path.exists() else None
        if state and state["signature"] != signature:
            raise SystemExit("Dataset, prompt or settings changed. Choose a fresh --output path.")
        if state and state["status"] == "complete":
            print(f"Already finished: {state['passed']}/{len(rows)}. {path}")
            return
        address = os.getenv("HF_ENDPOINT") or (state and state["endpoint"]) or input("HF inference URL: ")
        url = urlsplit(address.strip())
        if url.scheme != "https" or not (url.hostname or "").endswith(".endpoints.huggingface.cloud") or url.username or url.password:
            raise SystemExit("Expected the dedicated Hugging Face HTTPS endpoint URL.")
        endpoint = "https://"+url.hostname
        if state and state["endpoint"] != endpoint:
            raise SystemExit("Endpoint changed. Choose a fresh --output path.")
        token = (os.getenv("HF_TOKEN") or getpass.getpass("HF token: ")).strip()
        if not token:
            raise SystemExit("Missing HF token.")
        revision = (os.getenv("HF_MODEL_REVISION") or (state and state["model_revision"])
                    or input("Deployed model or adapter commit SHA (40 hex characters): ")).strip()
        if not re.fullmatch("[0-9a-f]{40}", revision):
            raise SystemExit("Record the deployed model or adapter commit SHA (40 lowercase hex) in HF_MODEL_REVISION.")
        if state is None:
            state = dict(signature=signature,label=args.label,endpoint=endpoint,model_revision=revision,
                         started_utc=datetime.now(timezone.utc).isoformat(),total=len(rows),
                         status="running",completed=0,passed=0,results=[])
        elif revision != state["model_revision"]:
            raise SystemExit("Model revision changed. Choose a fresh --output path.")
        save(path,state)
        print(f"Saving progress to {path}",flush=True)

        def predict(row):
            messages = [{"role":"system","content":prompt},
                        {"role":"user","content":f"Passage: {row['passage']}\nQuestion: {row['question']}"}]
            req = Request(endpoint+"/v1/chat/completions",
                          data=json.dumps(dict(settings,messages=messages)).encode(),
                          headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
            with urlopen(req,timeout=120) as response:
                return json.load(response)["choices"][0]["message"]["content"]

        evaluate(rows,state,path,predict)
        print(f"Automatic score: {state['passed']}/{state['total']}. Review quotes and reasons manually.")


if __name__ == "__main__":
    main()
