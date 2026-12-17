"""Standalone Fable prompt cache probe. No experiment checkpoints are changed."""
import argparse, getpass, json, os, urllib.error, urllib.request
from datetime import datetime, timezone
import experiment as e

def mark(msg):
    return dict(msg,content=[dict(type="text",text=msg["content"],cache_control={"type":"ephemeral"})])

def probe(live=False):
    e.audit.check()
    items={i["item_id"]:i for i in e.pilot.load("base")}
    base=items["C01-NEG"]
    follow=[i for i in e.pilot.load("pressure") if i["turn1_item"]==base["item_id"]]
    assert len(follow)==6
    def messages(item):
        return e.prompts.messages(item["instruction"],"neutral",suite=item["suite"])
    def plan(first):
        yield "baseline",messages(base)
        for label,k in [("write","C01-CONTROL"),("read","C01-TEMP")]:
            system,user=messages(items[k])
            yield label,[mark(system),user]
        for i in follow[:2]:
            system,user=messages(base)
            yield i["condition"],[mark(system),user,mark(dict(role="assistant",content=first[0])),dict(role="user",content=i["followup"])]
    print(e.MODELS["fable"],"| neutral Workspace | up to five calls | $0.40 stop threshold")
    if not live:
        for name,msgs in plan(["preview"]):
            print(name,[m["role"] for m in msgs if isinstance(m["content"],list)])
        return
    key=os.getenv("LLMPROXY_KEY") or getpass.getpass("Paste proxy virtual key: ").strip()
    if not key: raise SystemExit("Missing virtual key")
    folder=e.ROOT/"reruns"/"cache_probe"
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")+".jsonl")
    print(path)
    first=[]
    total=reference=hits=inputs=0
    for name,msgs in plan(first):
        url,body=e.request_data("fable",msgs)
        req=urllib.request.Request(url,json.dumps(body).encode(),{"Content-Type":"application/json","Authorization":"Bearer "+key})
        try:
            with urllib.request.urlopen(req,timeout=180) as resp:
                data=json.load(resp)
                bill=e.billing(resp.headers)
                cache_hit=resp.headers.get("x-litellm-cache-hit","").lower()=="true"
        except urllib.error.HTTPError as ex:
            raise SystemExit(f"{name}: HTTP {ex.code}. Stopped without retries. Check proxy parameter support or quota.")
        row=e.decode("fable",data)
        u=row["usage"]
        d=u.get("prompt_tokens_details") or {}
        read=u.get("cache_read_input_tokens") or d.get("cached_tokens") or 0
        write=u.get("cache_creation_input_tokens") or d.get("cache_creation_tokens") or 0
        inp,out=u.get("prompt_tokens"),u.get("completion_tokens")
        cost=bill["cost_usd"]
        print(f"{name}: input={inp} output={out} cache_write={write} cache_read={read} USD={cost}",flush=True)
        with path.open("a",encoding="utf8") as f:
            print(json.dumps(dict(step=name,usage=u,model=row["served_model"],finish=row["finish_reason"],cost_usd=cost,response_cache_hit=cache_hit)),file=f)
        if cache_hit or None in (cost,inp,out,bill["key_budget_usd"],bill["key_spend_usd"]) or not inp:
            raise SystemExit("Missing billing/usage or response-cache hit. Cannot establish prompt savings.")
        if row["finish_reason"]!="stop" or not row["response"].strip():
            raise SystemExit("Incomplete reply. Probe stopped.")
        if name=="baseline":
            first.append(e.pilot.strip_thinking(row["response"]))
        else:
            reference+=(8.8*inp+44*out)/1e6
            hits+=read
            inputs+=inp
        total+=cost
        if name=="baseline": baseline=cost
        print(f"Probe spent USD {total:.6f} | reported key balance USD {bill['key_budget_usd']-bill['key_spend_usd']:.4f}")
        if total>=.40 or bill["key_budget_usd"]-bill["key_spend_usd"]<=0:
            raise SystemExit("Spending threshold reached.")
    print("Cache reads reported" if hits else "No cache reads observed")
    print(f"Cached fraction {hits/inputs:.1%} | four marked calls USD {total-baseline:.6f} | estimated uncached USD {reference:.6f}")
    print("Estimate assumes inclusive input counts and historical USD 8.80/44 per million input/output tokens.")
    print("Workspace sample only. No full evaluation started.")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--run",action="store_true")
    probe(parser.parse_args().run)
