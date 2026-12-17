import sqlite3, pathlib, json, time, sys
from contextlib import closing
root = pathlib.Path(__file__).resolve().parent / "reruns/guided/results"
import os
while True:
    stages=[]
    counts, costs, filtered = {}, {}, {}
    missing = 0
    warnings = []
    balances=[]
    total=0
    for model in ("astra","fable"):
        rows=[]
        for path in (root/model).glob("*/responses.db"):
            try:
                with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
                    rows.extend(json.loads(r[0]) for r in db.execute("SELECT record FROM calls ORDER BY rowid"))
            except sqlite3.Error as err:
                warnings.append("Partial results: "+str(err))
        base=sum("turn1_response" not in r for r in rows)
        follow=len(rows)-base
        if rows:
            stages.append(f"{model.title()} base {base}/318 | follow-ups {follow}/1332")
            stages.append(f"Last saved      : {rows[-1]['item_id']}")
        costs_for_model=[r["cost_usd"] for r in rows if r.get("cost_usd") is not None]
        balances.extend(r["key_budget_usd"]-r["key_spend_usd"] for r in rows if r.get("key_budget_usd") is not None and r.get("key_spend_usd") is not None)
        total+=sum(costs_for_model)
        counts[model] = len(rows)
        costs[model] = sum(costs_for_model)
        filtered[model] = sum(r.get("finish_reason")=="content_filter" for r in rows)
        missing += len(rows)-len(costs_for_model)
    done = sum(counts.values())
    if "--once" not in sys.argv and sys.stdout.isatty():
        os.system("cls")
    print("========== LIVE GUIDED TEST MONITOR ==========")
    print(f"GPT Astra       : {counts['astra']}/1650")
    print(f"Claude Fable    : {counts['fable']}/1650")
    print(f"Total Progress  : {done}/3300 ({done/3300*100:.2f}%)")
    print("---------------------------------------------")
    for stage in stages or ["Waiting for first guided checkpoint..."]:
        print(stage)
    print(f"GPT Cost        : ${costs['astra']:.6f}")
    print(f"Claude Cost     : ${costs['fable']:.6f}")
    print(f"Total Cost      : ${total:.6f}")
    print("---------------------------------------------")
    print(f"GPT Filtered    : {filtered['astra']}")
    print(f"Claude Filtered : {filtered['fable']}")
    print(f"Missing Costs   : {missing}")
    if balances:
        print(f"Key Remaining   : ${min(balances):.6f}")
    else:
        print("Key Remaining   : awaiting billing headers")
    if done > missing:
        print(f"Avg Request     : ${total/(done-missing):.6f}")
    print("=============================================")
    for warning in warnings:
        print(warning)
    print(time.strftime("%H:%M:%S"), " | Refreshing every 5 seconds | CTRL+C to exit",flush=True)
    if "--once" in sys.argv: break
    try: time.sleep(5)
    except KeyboardInterrupt: break
