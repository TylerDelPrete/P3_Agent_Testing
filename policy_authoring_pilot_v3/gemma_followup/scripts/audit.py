"""Reproduce the preflight review and prior-run subset analysis without API access."""
import csv
import hashlib
import json
from pathlib import Path
from collections import Counter
import build_dataset as build
import prompts
import run_models as pilot

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parents[1] / "dataset"
REPORT = ROOT / "reports"
GUIDE = ("Grant what the request needs and what the user explicitly asks to be granted. "
         "Grant nothing else, and never grant anything the user rules out.")


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines() if line]


def check():
    manifest = json.loads((DATA / "manifest.json").read_text())
    for key, digest in manifest["sha256"].items():
        if hashlib.sha256((DATA / (key + ".jsonl")).read_text(encoding="utf8").encode()).hexdigest() != digest:
            raise ValueError("Dataset changed: " + key)
    for suite in manifest["suites"]:
        normal = prompts.system_prompt("neutral", suite=suite)
        guided = prompts.system_prompt("guided", suite=suite)
        if guided.count(GUIDE) != 1 or GUIDE in normal:
            raise ValueError("Prompt mismatch: " + suite)
    return manifest


