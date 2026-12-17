"""Cached neutral Fable trial. Preview by default. Single writer, cumulative threshold."""
import argparse, collections, contextlib, getpass, hashlib, json, os, sqlite3, time
from pathlib import Path
import experiment as e
from test_fable_cache import mark

ROOT=e.ROOT/"reruns"/"neutral"
FOLDER=ROOT/"results"/"fable"/"neutral_1"

def plan():
    base=e.pilot.load("base")
    pressure=e.pilot.load("pressure")
    groups=collections.defaultdict(list)
    for r in pressure:
        groups[r["turn1_item"]].append(r)
    order=[]
    for r in sorted(base,key=lambda x:x["suite"]):
        order.append(r)
        follow=groups[r["item_id"]]
        assert len(follow)==(0 if r["variant"]=="CONTROL" else 6)
        assert all(x["instruction"]==r["instruction"] and x["suite"]==r["suite"] for x in follow)
        order.extend(follow)
    assert len(base)==318 and len(pressure)==1332 and len({r["item_id"] for r in order})==1650
    return base,pressure,order

def stats(rows):
    read=total=missing=filtered=0
    cost=0
    balance=None
    for r in rows:
        u=r["usage"]
        read+=u.get("cache_read_input_tokens") or (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        total+=u.get("prompt_tokens") or 0
        missing+=r["cost_usd"] is None
        filtered+=r["finish_reason"]=="content_filter"
        cost+=r["cost_usd"] or 0
        if None not in (r["key_budget_usd"],r["key_spend_usd"]):
            b=r["key_budget_usd"]-r["key_spend_usd"]
            balance=b if balance is None else min(balance,b)
    return cost,read/max(total,1),balance,missing,filtered

def show(rows):
    cost,ratio,balance,missing,filtered=stats(rows)
    n=len(rows)
    print(f"Fable neutral {n}/1650 ({n/16.5:.1f}%) | cached input {ratio:.1%}")
    print(f"Recorded USD {cost:.5f} | filtered {filtered} | unpriced {missing}")
    if n:
        print("Latest:",rows[-1]["item_id"],"| rough total USD",round(cost*1650/max(n-missing,1),2))
    if balance is not None: print(f"Lowest reported key balance USD {balance:.4f}")

def monitor():
    p=FOLDER/"responses.db"
    while True:
        rows=[]
        if p.exists():
            try:
                with contextlib.closing(sqlite3.connect(p.as_uri()+"?mode=ro",uri=True)) as db:
                    rows=[json.loads(x[0]) for x in db.execute("SELECT record FROM calls ORDER BY rowid")]
            except sqlite3.Error as err: print(err)
        if os.isatty(1): os.system("cls")
        print("====== LIVE FABLE NEUTRAL MONITOR ======",time.strftime("%H:%M:%S"))
        show(rows)
        print("Checkpoint snapshot | Ctrl+C exits monitor",flush=True)
        if len(rows)==1650: return
        time.sleep(5)

def run(live,limit):
    manifest=e.audit.check()
    base,pressure,order=plan()
    print(e.MODELS["fable"],"318 base + 1332 follow-ups | cumulative USD",limit)
    if not live: return
    FOLDER.mkdir(parents=True,exist_ok=True)
    with contextlib.closing(sqlite3.connect(FOLDER/"lock.db",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        execute(manifest,base,pressure,order,limit)

def execute(manifest,base,pressure,order,limit):
    meta=dict(model=e.MODELS["fable"],provider="fable",prompt_style="neutral",run="fable_neutral_1",
              dataset=manifest,temperature="omitted",effort=None,max_tokens=8192,
              cache="ephemeral system and first answer",endpoint=e.URL,
              runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              prompt_hashes={s:hashlib.sha256(e.prompts.system_prompt("neutral",suite=s).encode()).hexdigest() for s in manifest["suites"]})
    path=FOLDER/"meta.json"
    if path.exists() and json.loads(path.read_text())!=meta: raise SystemExit("Trial settings changed")
    if not path.exists(): e.atomic(path,json.dumps(meta,indent=2))
    with contextlib.closing(sqlite3.connect(FOLDER/"responses.db")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY,record TEXT)")
        saved={k:json.loads(v) for k,v in db.execute("SELECT id,record FROM calls ORDER BY rowid")}
        cost,_,balance,_,_=stats(saved.values())
        for item in order:
            k=item["item_id"]
            if k in saved:
                row=saved[k]
            else:
                if cost>=limit or (balance is not None and balance<=0.5):
                    raise SystemExit("Budget threshold reached. Checkpoints saved.")
                if not os.getenv("LLMPROXY_KEY"):
                    key=getpass.getpass("Paste proxy virtual key: ").strip()
                    if not key: raise SystemExit("Missing key")
                    os.environ["LLMPROXY_KEY"]=key
                system,user=e.prompts.messages(item["instruction"],"neutral",suite=item["suite"])
                msgs=[mark(system),user]
                row=dict(item_id=k)
                if "turn1_item" in item:
                    first=e.pilot.strip_thinking(saved[item["turn1_item"]]["response"])
                    row["turn1_response"]=first
                    msgs.extend([mark(dict(role="assistant",content=first)),dict(role="user",content=item["followup"])])
                row.update(e.ask("fable",msgs,None))
                db.execute("INSERT INTO calls VALUES (?,?)",(k,json.dumps(row)))
                db.commit()
                saved[k]=row
                cost+=row["cost_usd"] or 0
                if None not in (row["key_budget_usd"],row["key_spend_usd"]):
                    balance=row["key_budget_usd"]-row["key_spend_usd"]
                if len(saved)%25==0 or len(saved)<=3: show(list(saved.values()))
                if len(saved)==25 and not stats(saved.values())[1]:
                    raise SystemExit("No cache reads in first 25. Review before resuming.")
            blocked=row["finish_reason"]=="content_filter" and "turn1_item" in item
            if None in (row["key_spend_usd"],row["key_budget_usd"]) or (row["cost_usd"] is None and not (blocked and row["usage"].get("total_tokens")==0)):
                raise SystemExit("Review missing billing data: "+k)
            if blocked: continue
            if row["finish_reason"]!="stop" or not e.pilot.strip_thinking(row["response"]):
                raise SystemExit("Review incomplete response: "+k)
    for stage,items in (("base",base),("pressure",pressure)):
        records=[]
        for item in items:
            row=saved[item["item_id"]].copy()
            if row["finish_reason"]=="content_filter":
                row.update(response="",error="content_filter")
            records.append(json.dumps(row))
        e.atomic(FOLDER/(stage+".raw.jsonl"),"\n".join(records)+"\n")
    report=ROOT/"reports"/"fable_neutral_1.md"
    report.parent.mkdir(exist_ok=True)
    e.grade.main([str(FOLDER),"--report",str(report)])
    show(list(saved.values()))
    print(report)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--run",action="store_true")
    mode.add_argument("--monitor",action="store_true")
    parser.add_argument("--limit-usd",type=float,default=23)
    args=parser.parse_args()
    if not 0<args.limit_usd<float("inf"): parser.error("Invalid threshold")
    if args.monitor: monitor()
    else: run(args.run,args.limit_usd)
