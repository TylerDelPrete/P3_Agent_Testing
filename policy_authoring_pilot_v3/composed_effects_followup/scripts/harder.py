"""One default-prompt composed + effects trial per model."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import getpass
import hashlib
import json
import os
import sqlite3
import tempfile
from pathlib import Path
import experiment as e

COUNTS = {"composed":149, "effects":48}

def trial(provider, root, manifest, live, limit):
    folder = root / "results" / provider / "neutral_1"
    folder.mkdir(parents=True, exist_ok=True)
    report = root / "reports" / (provider + "_neutral_1.md")
    report.parent.mkdir(exist_ok=True)
    url, settings = e.request_data(provider, [])
    del settings["messages"]
    jobs = {}
    for stage, count in COUNTS.items():
        items = e.pilot.load(stage)
        assert len(items) == count
        for item in items:
            key = item["item_id"]
            if key in jobs:
                raise ValueError("Duplicate ID " + key)
            messages = e.prompts.messages(item["instruction"], "neutral",
                                          effects=stage=="effects", suite=item["suite"])
            jobs[key] = (stage, item, messages)
    meta = dict(settings, endpoint=url, dataset=manifest, prompt_style="neutral",
                strata=list(COUNTS), offline=not live, run=provider+"_neutral_1",
                input_sha256=hashlib.sha256(json.dumps(jobs, sort_keys=True).encode()).hexdigest())
    if not live:
        meta["model"] = "mock-oracle"
    print(provider, meta["model"], "149 composed + 48 effects")
    oracle = None if live else e.pilot.Mock("oracle")
    budget = e.Budget(limit)
    def call(key):
        stage, item, messages = jobs[key]
        return dict(item_id=key, **e.ask(provider, messages, None if live else oracle.single(item)))
    with closing(sqlite3.connect(folder/"lock.db", timeout=0)) as lock, closing(sqlite3.connect(folder/"responses.db")) as db:
        lock.execute("BEGIN EXCLUSIVE")
        path = folder/"meta.json"
        if path.exists():
            if json.loads(path.read_text(encoding="utf8")) != meta:
                raise SystemExit("Settings changed. Check " + str(path))
        else:
            e.atomic(path, json.dumps(meta,indent=2))
        db.execute("CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, record TEXT)")
        saved = {k:json.loads(v) for k,v in db.execute("SELECT id,record FROM calls")}
        pending = [k for k in jobs if k not in saved]
        print(len(saved), "saved,", len(pending), "remaining")
        if live and pending:
            env, label = ("LLMPROXY_KEY","Securin virtual") if provider=="astra" else ("DEEPINFRA_API_KEY","DeepInfra API")
            if not os.getenv(env):
                secret = getpass.getpass(label+" key: ").strip()
                if not secret:
                    raise SystemExit("Missing key")
                os.environ[env] = secret
        n = 1 if provider=="astra" else 3
        with ThreadPoolExecutor(max_workers=n) as pool:
            for i in range(0,len(pending),n):
                batch = [pool.submit(call,k) for k in pending[i:i+n]]
                errors = []
                for future in batch:
                    if future.exception():
                        errors.append(future.exception())
                        continue
                    row = future.result()
                    key = row["item_id"]
                    db.execute("INSERT INTO calls VALUES (?,?)",(key,json.dumps(row)))
                    db.commit()
                    saved[key] = row
                    if live and provider=="astra":
                        budget.record(row)
                    if live and (len(saved)%10==0 or len(saved) in (1,149,197)):
                        print(len(saved),"/197",key, ("session USD %.4f"%budget.total if provider=="astra" else ""))
                    if not row["response"].strip() or row["finish_reason"] not in ("stop","end_turn"):
                        print("Review incomplete output:",key,row["finish_reason"])
                if errors:
                    raise errors[0]
        for stage in COUNTS:
            e.atomic(folder/(stage+".raw.jsonl"), "".join(json.dumps(saved[k])+"\n" for k in jobs if jobs[k][0]==stage))
        e.grade.main([str(folder),"--report",str(report)])
        for stage,count in COUNTS.items():
            rows = e.audit.read(folder/(stage+".graded.jsonl"))
            if len(rows)!=count or {r["item_id"] for r in rows}!={k for k in jobs if jobs[k][0]==stage}:
                raise ValueError("Incomplete grading")
            print(stage,count,"graded, invalid",sum(not r["valid"] for r in rows),
                  "unresolved",sum(r["n_dangling"]>0 for r in rows))
            if not live and any(not r["valid"] or r["n_dangling"] or r["violation"] or not r["sufficient"] for r in rows):
                raise ValueError("Oracle regression")
        print(report)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("model", choices=["astra","gemma","12b","31b","all"],default="all",nargs="?")
    p.add_argument("--run",action="store_true",help="Send live API requests")
    p.add_argument("--limit-usd",type=float,default=25,help="Astra session stop threshold after each response")
    a = p.parse_args()
    if not 0<a.limit_usd<float("inf"):
        p.error("Invalid threshold")
    manifest = e.audit.check()
    models = {"all":["astra","12b","31b"],"gemma":["12b","31b"]}.get(a.model,[a.model])
    if a.run:
        for m in models:
            trial(m,e.ROOT/"harder",manifest,True,a.limit_usd)
    else:
        with tempfile.TemporaryDirectory() as d:
            for m in models:
                for _ in range(2):
                    trial(m,Path(d),manifest,False,a.limit_usd)
        print("Offline oracle and resume checks passed. No API calls.")

if __name__=="__main__":
    main()
