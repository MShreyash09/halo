"""Evaluate the team's ten pilot rows. Repeat the command to resume."""
import argparse
import getpass
import hashlib
import json
import os
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from run import MODEL, ROOT, score
from validate import check_duplicates_and_leakage, load_jsonl, validate_row, validate_spec


def save(path, state):
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(state, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def evaluate(rows, state, path, predict):
    done = {item["id"] for item in state["results"]}
    for row in rows:
        if row["id"] in done:
            continue
        try:
            raw = predict(row)
        except (HTTPError, URLError, OSError, KeyError, IndexError, TypeError, ValueError) as exc:
            status = exc.code if isinstance(exc, HTTPError) else None
            state.update(status="paused", interruption={"id":row["id"], "http_status":status,
                         "error_type":type(exc).__name__})
            save(path, state)
            raise SystemExit(f"Paused at {row['id']} ({status or type(exc).__name__}). Resume with the same command.") from None
        try:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict) or not isinstance(parsed.get("kind"), str):
                errors = ["Expected an object with a string kind."]
            else:
                errors = validate_spec(parsed, row["passage"], row["rule_meta"])
                for key in ("n", "focus"):
                    if key in row["gold"] and parsed.get(key) != row["gold"][key]:
                        errors.append(f"{key} differs from the expected value.")
        except (ValueError,TypeError):
            parsed, errors = None, ["Invalid JSON."]
        passed = not errors and score(raw, row)
        state["results"].append(dict(id=row["id"], raw=raw, prediction=parsed,
                                     automatic_pass=passed, validation_errors=errors))
        state.update(status="running", interruption=None, completed=len(state["results"]),
                     passed=sum(item["automatic_pass"] for item in state["results"]))
        save(path, state)
        print(f"{row['id']}: {'pass' if passed else 'fail'} ({state['completed']}/{len(rows)})", flush=True)
    state.update(status="complete", accuracy=state["passed"]/len(rows))
    save(path, state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT/"runs"/"pilot_10.json")
    parser.add_argument("--check", action="store_true", help="Validate inputs without inference")
    args = parser.parse_args()
    dataset = ROOT/"pilot_10.jsonl"
    rows = load_jsonl(dataset)
    errors = check_duplicates_and_leakage(rows)
    for row in rows:
        errors.extend(validate_row(row))
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Validated {len(rows)} pilot rows.")
    if args.check:
        return
    prompt = (ROOT/"prompt.txt").read_text(encoding="utf8").strip()
    settings = dict(model=MODEL, temperature=0, seed=42, max_tokens=550)
    signature = dict(dataset_sha256=hashlib.sha256(dataset.read_bytes()).hexdigest(),
                     prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(), settings=settings)
    path = args.output.resolve()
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
        if state is None:
            revision = os.getenv("HF_MODEL_REVISION") or input("Deployed model revision (Enter if unknown): ").strip()
            state = dict(signature=signature,endpoint=endpoint,reported_revision=revision or None,
                         started_utc=datetime.now(timezone.utc).isoformat(),total=len(rows),
                         status="running",completed=0,passed=0,results=[])
        elif os.getenv("HF_MODEL_REVISION") and os.environ["HF_MODEL_REVISION"] != state["reported_revision"]:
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
