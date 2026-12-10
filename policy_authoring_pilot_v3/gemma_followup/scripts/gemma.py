"""Run the Gemma replication on DeepInfra with isolated trial checkpoints."""
import argparse
import contextlib
import getpass
import os
import sqlite3

import sys
from pathlib import Path
sys.path.insert(1, str(Path(__file__).resolve().parents[2]))
import experiment as exp


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["offline", "smoke", "full"], default="offline")
    parser.add_argument("--model", choices=["both", *exp.GEMMA], default="both")
    parser.add_argument("--workers", type=int, choices=range(1, 17), default=3)
    args = parser.parse_args()
    root = exp.ROOT.parent / "reruns" / args.mode
    root.mkdir(parents=True, exist_ok=True)
    manifest = exp.audit.check()
    if args.mode != "offline" and not os.getenv("DEEPINFRA_API_KEY"):
        key = getpass.getpass("DeepInfra API key: ").strip()
        if not key:
            raise SystemExit("Missing DeepInfra key")
        os.environ["DEEPINFRA_API_KEY"] = key
    models = list(exp.GEMMA) if args.model == "both" else [args.model]
    plan = ["neutral_1", "guided_1"] if args.mode == "smoke" else exp.PLAN
    with contextlib.closing(sqlite3.connect(root / "lock.db", timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        for model in models:
            for label in plan:
                print(exp.GEMMA[model], label, flush=True)
                exp.run(model, label, args, manifest, root)
            if args.mode != "smoke":
                exp.compare.report(root, model, plan)
    print("Reports:", root / "reports")


if __name__ == "__main__":
    main()
