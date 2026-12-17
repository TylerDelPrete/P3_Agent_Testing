"""Single Astra default-prompt trial. Reuse the commercial runner unchanged."""
import argparse, os, sqlite3
from contextlib import closing
import experiment as e

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--limit-usd", type=float, default=25)
    args = parser.parse_args()
    if not 0 < args.limit_usd < float("inf"):
        parser.error("Provide a positive finite limit")
    args.mode = "neutral"
    args.workers = 1
    args.budget = e.Budget(args.limit_usd)
    manifest = e.audit.check()
    root = e.ROOT / "reruns" / "neutral"
    print(e.MODELS["astra"], "neutral_1", len(e.pilot.load("base")), "base +",
          len(e.pilot.load("pressure")), "follow-ups. Session threshold USD",args.limit_usd)
    if not args.run:
        return
    if not os.getenv("LLMPROXY_KEY"):
        import getpass
        key = getpass.getpass("Paste proxy virtual key: ").strip()
        if not key:
            raise SystemExit("Missing key")
        os.environ["LLMPROXY_KEY"] = key
    root.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(root/"lock.db",timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        e.run("astra","neutral_1",args,manifest,root)
    print(root/"reports"/"astra_neutral_1.md")

if __name__=="__main__":
    main()
