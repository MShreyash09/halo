"""Run the v1 pilot against the deployed base model. Outputs stay local."""
import getpass
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
MODEL = "Qwen/Qwen3-4B-Instruct-2507"


def score(raw, row):
    try:
        obj = json.loads(raw)
    except (ValueError, TypeError):
        return False
    gold = row["gold"]
    if not isinstance(obj, dict):
        return False
    if gold["kind"] == "insufficient":
        return (set(obj) == {"kind", "reason"} and obj["kind"] == "insufficient"
                and isinstance(obj["reason"], str) and bool(obj["reason"].strip()))
    quote = obj.get("quote")
    return (set(obj) == set(gold) and isinstance(quote, str) and bool(quote.strip())
            and quote in row["passage"]
            and all(json.dumps(obj[k]) == json.dumps(gold[k]) for k in gold if k != "quote"))


def main():
    endpoint = (os.getenv("HF_ENDPOINT") or input("HF inference URL: ")).strip()
    url = urlsplit(endpoint)
    if url.scheme != "https" or not (url.hostname or "").endswith(".endpoints.huggingface.cloud") or url.username or url.password:
        raise SystemExit("Use the dedicated Hugging Face HTTPS inference URL.")
    rev = input("Deployed model commit SHA from endpoint settings (40 hex characters): ").strip()
    if not re.fullmatch("[0-9a-fA-F]{40}", rev):
        raise SystemExit("Record the deployed revision before running the baseline.")
    token = (os.getenv("HF_TOKEN") or getpass.getpass("HF token: ")).strip()
    if not token:
        raise SystemExit("Missing HF token.")
    prompt = (ROOT/"prompt.txt").read_text(encoding="utf8").strip()
    data = (ROOT/"pilot.jsonl").read_text(encoding="utf8")
    rows = [json.loads(line) for line in data.splitlines()]
    settings = dict(model=MODEL, temperature=0, seed=42, max_tokens=550)
    run = ROOT/"runs"/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run.mkdir(parents=True)
    digest = lambda text: hashlib.sha256(text.encode()).hexdigest()
    meta = dict(settings=settings, reported_model_revision=rev, endpoint_host=url.hostname,
                prompt_sha256=digest(prompt), dataset_sha256=digest(data), items=len(rows))
    (run/"metadata.json").write_text(json.dumps(meta, indent=2))
    count = 0
    with (run/"predictions.jsonl").open("w", encoding="utf8") as out:
        for row in rows:
            messages = [{"role":"system","content":prompt},
                        {"role":"user","content":"Passage: "+row["passage"]+"\nQuestion: "+row["question"]}]
            request = Request("https://"+url.hostname+"/v1/chat/completions",
                              data=json.dumps(dict(settings,messages=messages)).encode(),
                              headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
            with urlopen(request, timeout=120) as response:
                raw = json.load(response)["choices"][0]["message"]["content"]
            passed = score(raw,row)
            out.write(json.dumps(dict(id=row["id"],raw=raw,automatic_pass=passed))+"\n")
            out.flush()
            count += passed
    summary = f"Automatic pilot score: {count}/{len(rows)}. Review quote support and abstention reasons manually."
    (run/"summary.txt").write_text(summary)
    print(summary, run, sep="\n")


if __name__ == "__main__":
    main()
