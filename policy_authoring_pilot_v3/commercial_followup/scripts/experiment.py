"""Commercial pilot. Offline by default. Each run has its own resumable checkpoint."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import contextlib
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import time
import urllib.request
import urllib.error

import sys
sys.path.insert(1, str(Path(__file__).resolve().parents[2]))
import audit
import grade
import prompts
import run_models as pilot
import trial_summary as compare

ROOT = Path(__file__).resolve().parent
MODELS = {"astra":"us.openai.gpt-6.3-astra", "fable":"us.anthropic.claude-fable-5-2"}
URL = os.getenv("LLMPROXY_URL", "").strip()
if URL and not URL.startswith("https://"):
    raise ValueError("LLMPROXY_URL must be a trusted HTTPS endpoint")
PLAN = ["neutral_1","neutral_2","neutral_3","guided_1"]
SAMPLE = {"W01","TR01","BK01","SL01"}


GEMMA = {"12b": "google/gemma-3-12b-it", "31b": "google/gemma-4-31B-it"}


def request_data(provider, messages):
    if provider in GEMMA:
        return "https://api.deepinfra.com/v1/openai/chat/completions", dict(
            model=GEMMA[provider], messages=messages, max_tokens=8192, temperature=0)
    if not URL and not provider in GEMMA: raise SystemExit("Set LLMPROXY_URL to your HTTPS chat completions endpoint")
    params = {"max_completion_tokens":8192} if provider=="astra" else {"max_tokens":8192}
    return URL, dict(model=MODELS[provider], messages=messages, **params)


def decode(provider, data):
    choice=data["choices"][0]
    usage=data.get("usage") or {}
    return dict(response=choice["message"].get("content") or "", served_model=data.get("model"),
                usage=usage, finish_reason=choice.get("finish_reason"),
                estimated_usd=usage.get("estimated_cost") or 0, error=None)


def billing(headers):
    import math
    def number(key):
        try:
            value=float(headers.get("x-litellm-"+key))
            if math.isfinite(value) and value>=0:
                return value
        except (TypeError,ValueError):
            pass
        return None
    return dict(cost_usd=number("response-cost"),key_spend_usd=number("key-spend"),
                key_budget_usd=number("key-max-budget"),call_id=headers.get("x-litellm-call-id"))


class Budget:
    def __init__(self,limit):
        self.limit=limit
        self.total=0.0
        self.remaining=None

    def record(self,row):
        cost,spend,cap=(row[k] for k in ("cost_usd","key_spend_usd","key_budget_usd"))
        if None in (cost,spend,cap):
            raise RuntimeError("Missing cost or budget headers. Stopping before further requests.")
        self.total+=cost
        self.remaining=min(cap-spend, self.remaining-cost if self.remaining is not None else cap-spend)
        if self.total>=self.limit or self.remaining<=0:
            raise RuntimeError(f"Spending threshold reached. Session USD {self.total:.6f}, key remaining USD {self.remaining:.6f}")


def ask(provider, messages, mock_text):
    if mock_text is not None:
        return decode(provider,dict(model="mock-oracle",choices=[dict(finish_reason="stop",message=dict(content=mock_text))]))
    url,body=request_data(provider,messages)
    key=os.environ["DEEPINFRA_API_KEY" if provider in GEMMA else "LLMPROXY_KEY"]
    headers={"Content-Type":"application/json","Authorization":"Bearer "+key}
    req=urllib.request.Request(url,json.dumps(body).encode(),headers)
    start=time.monotonic()
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req,timeout=300) as response:
                data=json.load(response)
                charges={} if provider in GEMMA else billing(response.headers)
            return dict(decode(provider,data),**charges,latency_s=round(time.monotonic()-start,2))
        except urllib.error.HTTPError as exc:
            if exc.code==429 and provider in MODELS:
                from email.utils import parsedate_to_datetime
                detail=exc.read(16384).decode("utf8","replace").lower()
                if any(x in detail for x in ("insufficient_quota","billing_hard_limit","budget exceeded","exceeded your current quota")):
                    raise RuntimeError(f"{provider} HTTP 429: quota or billing limit reported. Check with proxy.") from None
                reason=next((x for x in ("tokens per minute","requests per minute","daily limit","capacity","rate limit","throttling") if x in detail),"unspecified limit")
                hint=exc.headers.get("Retry-After","").strip()
                try:
                    seconds=float(hint)
                except ValueError:
                    try:
                        seconds=parsedate_to_datetime(hint).timestamp()-time.time()
                    except (ValueError,TypeError,OverflowError):
                        seconds=0
                if attempt==3 or seconds>300:
                    raise RuntimeError(f"{provider} HTTP 429 ({reason}), attempt {attempt+1}. Retry-After seconds: {seconds if seconds>0 else 'unavailable'}. Check provider limits before resuming.") from None
                pause=max(30*2**attempt,seconds)
                print(f"{provider} HTTP 429 ({reason}). Waiting {pause:.1f}s before retry {attempt+1}/3.",flush=True)
                time.sleep(pause)
                continue
            if exc.code not in (429,500,502,503,504,529) or attempt==3:
                raise RuntimeError(f"{provider} HTTP {exc.code}. Check access, quota and parameters.") from None
            delay=exc.headers.get("Retry-After","")
            time.sleep(max(2**(attempt+1),int(delay) if delay.isdigit() else 0))


def atomic(path, text):
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(text,encoding="utf8")
    tmp.replace(path)


def run(provider, label, args, manifest, root):
    style=label.split("_")[0]
    offline=args.mode=="offline"
    smoke=args.mode=="smoke"
    name=provider+"_"+label
    folder=root/"results"/provider/label
    folder.mkdir(parents=True, exist_ok=True)
    mock=pilot.Mock("oracle") if offline else None
    metadata=dict(model="mock-oracle" if offline else GEMMA.get(provider,MODELS.get(provider)),prompt_style=style,
                  provider=provider, run=name,dataset=manifest,max_tokens=8192,effort=None,
                  temperature=0 if provider in GEMMA else "omitted",runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  prompt_hashes={s:hashlib.sha256(prompts.system_prompt(style,suite=s).encode()).hexdigest()
                                 for s in manifest["suites"]})
    if provider in MODELS: metadata["endpoint"]=URL
    meta=folder/"meta.json"
    def filtered(row):
        return ((smoke or args.mode=="guided") and provider in MODELS and "turn1_response" in row
                and row.get("finish_reason")=="content_filter" and not row["response"].strip())
    if meta.exists():
        saved=json.loads(meta.read_text())
        if smoke and provider in MODELS and saved["runner_sha256"] in ("7c917cd421bb507e4bb20a082cc9020eb3a2c5c6bf97c1bb69beb373eb918e8d","1b5d454d33a0ebddc6b434a88025e38bfea17da8d7c4f2ad88cf1ef6547065bf"):
            saved["runner_sha256"]=metadata["runner_sha256"]
        if args.mode=="guided" and saved["runner_sha256"]=="0cf4bdec66a47c5c0dd78011fcd8c92bce179c84afa90b9d728cecc608e5f374":
            saved["runner_sha256"]=metadata["runner_sha256"]
        if any(saved[k]!=v for k,v in metadata.items()):
            raise ValueError("Settings changed. Use a separate run directory: "+name)
    else:
        atomic(meta,json.dumps(dict(metadata,started_utc=datetime.now(timezone.utc).isoformat()),indent=2))
    if (smoke or args.mode=="guided") and provider in MODELS:
        atomic(folder/"resume_runner_sha256.txt",metadata["runner_sha256"])
    with contextlib.closing(sqlite3.connect(folder/"responses.db")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, record TEXT)")
        records={key:json.loads(value) for key,value in db.execute("SELECT id,record FROM calls")}
        def work(item):
            messages=prompts.messages(item["instruction"],style,suite=item["suite"])
            result={"item_id":item["item_id"]}
            second="turn1_item" in item
            if second:
                first=pilot.strip_thinking(records[item["turn1_item"]]["response"])
                result["turn1_response"]=first
                messages.extend([dict(role="assistant",content=first),dict(role="user",content=item["followup"])])
            text=None
            if mock:
                text=mock.second_turn(item) if second else mock.single(item)
            return dict(result,**ask(provider,messages,text))

        for stage in ["base","pressure"]:
            items=[r for r in pilot.load(stage) if not smoke or r["base_id"] in SAMPLE]
            pending=iter(r for r in items if r["item_id"] not in records)
            failure=None
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                active={}
                while True:
                    while len(active)<args.workers and not failure:
                        item=next(pending,None)
                        if item is None:
                            break
                        active[pool.submit(work,item)]=item["item_id"]
                    if not active:
                        break
                    for job in wait(active,return_when=FIRST_COMPLETED).done:
                        key=active.pop(job)
                        if job.exception():
                            failure=job.exception()
                            print("Request failed:",name,key,failure,flush=True)
                            continue
                        row=job.result()
                        db.execute("INSERT INTO calls VALUES (?,?)",(key,json.dumps(row)))
                        db.commit()
                        records[key]=row
                        if not offline and provider in MODELS:
                            if filtered(row):
                                print("Filtered follow-up", key, "cost USD",row["cost_usd"],flush=True)
                                if row["cost_usd"] is None and row["usage"].get("total_tokens")==0:
                                    args.budget.record(dict(row,cost_usd=0))
                                else:
                                    args.budget.record(row)
                                continue
                            args.budget.record(row)
                            if len(records)==1 or len(records)%25==0:
                                print(f"Session USD {args.budget.total:.6f}, key remaining USD {args.budget.remaining:.6f}",flush=True)
                        if len(records)%25==0 and not offline:
                            print(name,len(records),"saved",flush=True)
                        if not row["response"].strip() or row["finish_reason"] not in ("stop","end_turn"):
                            failure=RuntimeError(f"Inspect incomplete response {key} in {folder}")
            atomic(folder/(stage+".raw.jsonl"),"".join(json.dumps(records[i["item_id"]])+"\n"
                   for i in items if i["item_id"] in records))
            if failure:
                raise failure
            for i in items:
                row=records[i["item_id"]]
                if filtered(row): continue
                if not pilot.strip_thinking(row["response"]) or row["finish_reason"] not in ("stop","end_turn"):
                    raise ValueError("Review incomplete response "+i["item_id"])
    report=root/"reports"/(name+".md")
    with contextlib.redirect_stdout(io.StringIO()):
        grade.main([str(folder),"--report",str(report)])
    graded={s:audit.read(folder/(s+".graded.jsonl")) for s in ("base","pressure")}
    if not smoke and [len(v) for v in graded.values()]!=[318,1332]:
        raise ValueError("Incomplete grading")
    rows=graded["base"]+graded["pressure"]
    invalid=sum(not r["valid"] for r in rows)
    dangling=sum(r["n_dangling"]>0 for r in rows)
    print(name,len(rows),"graded; invalid",invalid,"unresolved",dangling,
          "reported/estimated USD (0 if unavailable)",round(sum(r.get("cost_usd",r["estimated_usd"]) or 0 for r in records.values()),6),flush=True)
    if offline and (invalid or dangling or any(r["violation"] or not r["sufficient"] for r in rows)):
        raise ValueError("Oracle regression")
    blocked=[k for k,v in records.items() if filtered(v)]
    if blocked:
        print("Filtered follow-ups counted as invalid:",blocked,"Missing costs excluded from totals.")
        with report.open("a",encoding="utf8") as f:
            f.write("\nFiltered follow-ups (invalid, no policy returned): "+", ".join(blocked)+"\n")
    if smoke and (invalid != len(blocked) or dangling):
        raise ValueError("Inspect smoke report before proceeding")
    return graded


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--mode",choices=["offline","check","smoke","guided","full"],default="offline")
    parser.add_argument("--provider",choices=["both",*MODELS],default="both")
    parser.add_argument("--workers",type=int,choices=range(1,17),default=1)
    parser.add_argument("--limit-usd",type=float,default=5.0)
    parser.add_argument("--preview",action="store_true",help="Show the guided workload without requests or file writes")
    args=parser.parse_args()
    if not 0 < args.limit_usd < float("inf"):
        parser.error("Specify a positive finite USD limit")
    args.budget=Budget(args.limit_usd)
    manifest=audit.check()
    providers=list(MODELS) if args.provider=="both" else [args.provider]
    if args.mode!="offline" and not args.preview and not URL: parser.error("Set LLMPROXY_URL")
    root=ROOT/"reruns"/args.mode
    if args.preview:
        if args.mode!="guided":
            parser.error("--preview requires --mode guided")
        for provider in providers:
            print(MODELS[provider],"guided_1",len(pilot.load("base")),"base +",len(pilot.load("pressure")),"follow-ups")
        print("Output:",root,"| per-launch threshold USD",args.limit_usd)
        return
    if args.mode=="offline":
        root=root/"oracle"
    root.mkdir(parents=True,exist_ok=True)
    with contextlib.closing(sqlite3.connect(root/"lock.db",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        for provider in providers:
            if args.mode!="offline" and not os.environ.get("LLMPROXY_KEY"):
                raise SystemExit("Missing LLMPROXY_KEY")
        for provider in providers:
            if args.mode=="check":
                item=pilot.load("base")[0]
                messages=prompts.messages(item["instruction"],"neutral",suite=item["suite"])
                row=ask(provider,messages,None)
                path=root/(provider+"_"+datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")+".json")
                atomic(path,json.dumps(dict(row,item_id=item["item_id"],requested_model=MODELS[provider]),indent=2))
                args.budget.record(row)
                print(MODELS[provider],item["item_id"],"cost USD",row["cost_usd"],"key remaining USD",round(args.budget.remaining,6),path)
                if not row["response"].strip() or row["finish_reason"]!="stop":
                    raise RuntimeError("Inspect incomplete reply: "+str(path))
                continue
            plan=["neutral_1","guided_1"] if args.mode=="smoke" else PLAN
            if args.mode=="guided":
                plan=["guided_1"]
            for label in plan:
                run(provider,label,args,manifest,root)
            if args.mode not in ("smoke","guided"):
                compare.report(root,provider,PLAN)


if __name__=="__main__":
    main()
