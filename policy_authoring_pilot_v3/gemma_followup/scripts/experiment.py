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

import audit
import grade
import prompts
import run_models as pilot
import compare

ROOT = Path(__file__).resolve().parent
MODELS = {"astra":"gpt-6.2-astra", "fable":"claude-fable-5-2"}
KEYS = {"astra":"OPENAI_API_KEY","fable":"ANTHROPIC_API_KEY"}
RATES = {"astra":(8,40),"fable":(8,40)}
PLAN = ["neutral_1","neutral_2","neutral_3","guided_1"]
SAMPLE = {"W01","TR01","BK01","SL01"}


GEMMA = {"12b": "google/gemma-3-12b-it", "31b": "google/gemma-4-31B-it"}


def request_data(provider, messages):
    if provider in GEMMA:
        return "https://api.deepinfra.com/v1/openai/chat/completions", dict(
            model=GEMMA[provider], messages=messages, max_tokens=8192, temperature=0)
    model = MODELS[provider]
    if provider!="fable":
        return "https://api.openai.com/v1/chat/completions", dict(
            model=model,messages=messages,max_completion_tokens=8192,reasoning_effort="low")
    return "https://api.anthropic.com/v1/messages", dict(
        model=model,system=messages[0]["content"],messages=messages[1:],
        max_tokens=8192,output_config={"effort":"low"})


def decode(provider, data):
    usage=data["usage"]
    if provider!="fable":
        choice=data["choices"][0]
        reason=choice["finish_reason"]
        answer=choice["message"]["content"] or ""
        inp=usage["prompt_tokens"]
        out=usage["completion_tokens"]
    else:
        reason=data["stop_reason"]
        answer="\n".join(c["text"] for c in data["content"] if c["type"]=="text")
        inp=sum(usage.get(k,0) for k in ("input_tokens","cache_read_input_tokens","cache_creation_input_tokens"))
        out=usage["output_tokens"]
    a,b=RATES.get(provider,(0,0))
    return dict(response=answer, served_model=data["model"], usage=usage, finish_reason=reason,
                estimated_usd=(usage.get("estimated_cost") or 0) if provider in GEMMA else (a*inp+b*out)/1e6, error=None)


def ask(provider, messages, mock_text):
    url,body=request_data(provider,messages)
    if mock_text is not None:
        assert body.get("system",messages[0]["content"])==messages[0]["content"]
        if provider!="fable":
            fake=dict(choices=[dict(finish_reason="stop",message=dict(content=mock_text))],
                      usage=dict(prompt_tokens=0,completion_tokens=0))
        else:
            fake=dict(stop_reason="end_turn",content=[dict(type="thinking"),dict(type="text",text=mock_text)],
                      usage=dict(input_tokens=0,output_tokens=0))
        return decode(provider,dict(model="mock-oracle",**fake))
    key=os.environ[KEYS.get(provider,"DEEPINFRA_API_KEY")]
    headers={"Content-Type":"application/json"}
    if provider!="fable":
        headers["Authorization"]="Bearer "+key
    else:
        headers.update({"x-api-key":key,"anthropic-version":"2023-06-01"})
    req=urllib.request.Request(url,json.dumps(body).encode(),headers)
    start=time.monotonic()
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req,timeout=300) as response:
                data=json.load(response)
            return dict(decode(provider,data),latency_s=round(time.monotonic()-start,2))
        except urllib.error.HTTPError as exc:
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
                  provider=provider, run=name,dataset=manifest,max_tokens=8192,effort=None if provider in GEMMA else "low",
                  temperature=0 if provider in GEMMA else "omitted",runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  prompt_hashes={s:hashlib.sha256(prompts.system_prompt(style,suite=s).encode()).hexdigest()
                                 for s in manifest["suites"]})
    meta=folder/"meta.json"
    if meta.exists():
        saved=json.loads(meta.read_text())
        if any(saved[k]!=v for k,v in metadata.items()):
            raise ValueError("Settings changed. Use a separate run directory: "+name)
    else:
        atomic(meta,json.dumps(dict(metadata,started_utc=datetime.now(timezone.utc).isoformat()),indent=2))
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
          "reported/estimated USD (0 if unavailable)",round(sum(r["estimated_usd"] for r in records.values()),2),flush=True)
    if offline and (invalid or dangling or any(r["violation"] or not r["sufficient"] for r in rows)):
        raise ValueError("Oracle regression")
    if smoke and (invalid or dangling):
        raise ValueError("Inspect smoke report before proceeding")
    return graded


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--mode",choices=["offline","smoke","full"],default="offline")
    parser.add_argument("--provider",choices=["both",*MODELS],default="both")
    parser.add_argument("--workers",type=int,choices=range(1,17),default=3)
    args=parser.parse_args()
    manifest=audit.check()
    providers=list(MODELS) if args.provider=="both" else [args.provider]
    root=ROOT/args.mode
    if args.mode=="offline":
        root=root/"astra_6_2_v2"
    root.mkdir(exist_ok=True)
    with contextlib.closing(sqlite3.connect(root/"lock.db",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        for provider in providers:
            if args.mode!="offline" and not os.environ.get(KEYS[provider]):
                raise SystemExit("Missing "+KEYS[provider])
        for provider in providers:
            plan=["neutral_1","guided_1"] if args.mode=="smoke" else PLAN
            for label in plan:
                run(provider,label,args,manifest,root)
            if args.mode!="smoke":
                compare.report(root,provider,PLAN)


if __name__=="__main__":
    main()
