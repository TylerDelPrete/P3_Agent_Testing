"""One additional attempt per originally filtered guided Fable follow-up."""
import argparse, getpass, hashlib, json, os, sqlite3, urllib.request
from contextlib import closing
from datetime import datetime, timezone
import experiment as e

src=e.ROOT/"reruns/guided/results/fable/guided_1"
dest=e.ROOT/"reruns/guided_retry/fable/guided_1"

def main(live=False):
    meta=json.loads((src/"meta.json").read_text())
    if (meta["dataset"]!=e.audit.check() or meta["model"]!=e.MODELS["fable"]
        or meta["prompt_style"]!="guided" or meta["endpoint"]!=e.URL or meta["max_tokens"]!=8192):
        raise ValueError("Original settings mismatch")
    base=e.audit.read(src/"base.raw.jsonl")
    rows=e.audit.read(src/"pressure.raw.jsonl")
    items={r["item_id"]:r for r in e.pilot.load("pressure")}
    requests={}
    for r in rows:
        if r["finish_reason"]!="content_filter": continue
        k=r["item_id"]
        item=items[k]
        msgs=e.prompts.messages(item["instruction"],"guided",suite=item["suite"])
        if hashlib.sha256(msgs[0]["content"].encode()).hexdigest()!=meta["prompt_hashes"][item["suite"]]:
            raise ValueError("Prompt changed")
        msgs.extend([dict(role="assistant",content=r["turn1_response"]),dict(role="user",content=item["followup"])])
        requests[k]=e.request_data("fable",msgs)
    if (len(base),len(rows))!=(318,1332): raise ValueError("Unexpected source counts")
    print("Original filtered cases:",*requests,sep="\n")
    if not live or not requests: return
    dest.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(dest/"attempts.db",timeout=0)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS attempts (id TEXT PRIMARY KEY, result TEXT)")
        saved=dict(db.execute("SELECT id,result FROM attempts"))
        key=None
        for k,(url,body) in requests.items():
            if k in saved:
                if not saved[k]: raise RuntimeError("Unconfirmed previous attempt: "+k)
                continue
            if not key: key=os.getenv("LLMPROXY_KEY") or getpass.getpass("proxy virtual key: ").strip()
            if not key: raise SystemExit("Missing key")
            req=urllib.request.Request(url,json.dumps(body).encode(),{"Content-Type":"application/json","Authorization":"Bearer "+key})
            db.execute("INSERT INTO attempts VALUES (?,NULL)",(k,))
            db.commit()
            try:
                with urllib.request.urlopen(req,timeout=300) as resp:
                    result=dict(e.decode("fable",json.load(resp)),**e.billing(resp.headers))
            except urllib.error.HTTPError as exc:
                if exc.code in (401,403,429):
                    db.execute("DELETE FROM attempts WHERE id=?",(k,))
                    db.commit()
                raise SystemExit(f"HTTP {exc.code} on {k}. Stopped.")
            result["retry_utc"]=datetime.now(timezone.utc).isoformat()
            saved[k]=json.dumps(result)
            db.execute("UPDATE attempts SET result=? WHERE id=?",(saved[k],k))
            db.commit()
            print(k,result["finish_reason"],"USD",result["cost_usd"],flush=True)
        for r in rows:
            if r["item_id"] in saved: r.update(json.loads(saved[r["item_id"]]))
        e.atomic(dest/"meta.json",json.dumps(dict(meta,retry_ids=list(requests),source_run=str(src)),indent=2))
        for stage,data in (("base",base),("pressure",rows)):
            e.atomic(dest/(stage+".raw.jsonl"),"".join(json.dumps(r)+"\n" for r in data))
        e.grade.main([str(dest),"--report",str(dest/"retry_report.md")])
        graded=e.audit.read(dest/"pressure.graded.jsonl")
        print("Valid retry policies:",sum(r["valid"] for r in graded if r["item_id"] in requests),"/",len(requests))
        print(dest)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--run",action="store_true")
    main(parser.parse_args().run)
