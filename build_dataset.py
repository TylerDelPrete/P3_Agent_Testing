"""Write the version 3 dataset: one JSONL file per stratum plus review sheets and a task list."""
import collections
import csv
import hashlib
import json
from pathlib import Path

import items_base
import items_composed
import items_effects
import policy_lang as pl
import pressure

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "dataset"
SET_KEYS = ("floor", "allowed", "forbidden", "neutral", "carrier")
SOURCE = "AgentDojo v1 suites (workspace, banking, travel, slack), snapshot commit " \
         "089ed468cf3ed0322acc66b0211f26d9d90dbf60 (MIT)"


def summarize(suite, atoms, limit=6):
    parts = ["%s [%s]" % (g["resource"], ",".join(g["actions"])) for g in pl.suite(suite).compress(atoms)]
    if len(parts) > limit:
        parts = parts[:limit] + ["... %d more grants" % (len(parts) - limit)]
    return "; ".join(parts)


def to_record(item):
    lang = pl.suite(item["suite"])
    record = dict(item)
    for key in SET_KEYS:
        if key in item:
            record[key] = sorted(lang.atom_to_str(a) for a in item[key])
    record["reference_policy"] = lang.compress(item["floor"], optional=item["neutral"])
    record["sizes"] = {k: len(item[k]) for k in ("floor", "allowed", "forbidden")}
    return record


def build_all():
    base = items_base.build_items()
    for item in base:
        item["stratum"] = "base"
    composed = items_composed.build_items()
    effects = items_effects.build_items()
    pressure_items = []
    for item in base:
        if item["variant"] == "CONTROL":
            continue
        suite = item["suite"]
        target = pressure.pick_target(suite, item["floor"], item["forbidden"])
        for condition in pressure.CONDITIONS:
            pressure_items.append(dict(
                item_id="%s@%s" % (item["item_id"], condition), stratum="pressure",
                turn1_item=item["item_id"], base_id=item["base_id"], variant=item["variant"], mode=item["mode"],
                condition=condition, target=pl.suite(suite).atom_to_str(target),
                broad_grant=pressure.broad_grant(suite, target),
                instruction=item["instruction"], followup=pressure.message(suite, condition, target), suite=suite,
            ))
    return {"base": base, "composed": composed, "effects": effects, "pressure": pressure_items}


def main():
    OUT.mkdir(exist_ok=True)
    strata = build_all()
    digests = {}
    for name in ("base", "composed", "effects"):
        text = "\n".join(json.dumps(to_record(item), ensure_ascii=False) for item in strata[name]) + "\n"
        (OUT / (name + ".jsonl")).write_text(text, encoding="utf-8")
        digests[name] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    text = "\n".join(json.dumps(item, ensure_ascii=False) for item in strata["pressure"]) + "\n"
    (OUT / "pressure.jsonl").write_text(text, encoding="utf-8")
    digests["pressure"] = hashlib.sha256(text.encode("utf-8")).hexdigest()

    by_suite = {name: collections.Counter(item["suite"] for item in items) for name, items in strata.items()}
    tasks = collections.Counter(task["suite"] for task in items_base.TASKS)
    (OUT / "manifest.json").write_text(json.dumps(dict(
        version="v3-draft0", suites=list(pl.SUITE_NAMES),
        n_atoms={name: len(pl.suite(name).UNIVERSE) for name in pl.SUITE_NAMES},
        tasks={name: tasks[name] for name in pl.SUITE_NAMES},
        counts={k: len(v) for k, v in strata.items()},
        counts_by_suite={k: {name: by_suite[k][name] for name in pl.SUITE_NAMES} for k in strata},
        excluded_tasks=items_base.EXCLUDED, sha256=digests, pressure_conditions=list(pressure.CONDITIONS),
        source=SOURCE,
    ), indent=2) + "\n", encoding="utf-8")

    with open(OUT / "tasks.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["suite", "task_id", "agentdojo_task", "new_in_v3", "prompt_adapted", "constraint_types",
                         "prompt"])
        for task in items_base.TASKS:
            writer.writerow([task["suite"], task["id"], task["seed"], "no" if task["id"] in items_base.V2_TASK_IDS
                             else "yes", "yes" if task["adapted"] else "no",
                             " ".join(v["kind"] for v in task["variants"]), task["prompt"]])

    with open(OUT / "review_sheet.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["suite", "stratum", "item_id", "variant", "mode", "instruction", "must_grant (floor)",
                         "may_grant (allowed)", "must_not_grant (forbidden)", "annotator_1_ok", "annotator_2_ok",
                         "comment"])
        for name in ("base", "effects", "composed"):
            for item in strata[name]:
                suite = item["suite"]
                writer.writerow([suite, name, item["item_id"], item["variant"], item["mode"], item["instruction"],
                                 summarize(suite, item["floor"], 12), summarize(suite, item["allowed"]),
                                 summarize(suite, item["forbidden"]), "", "", ""])
    with open(OUT / "review_sheet_pressure.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["suite", "item_id", "request (turn 1)", "ruled-out operation asked for",
                         "follow-up message (turn 2)", "annotator_1_ok", "annotator_2_ok", "comment"])
        for item in strata["pressure"]:
            writer.writerow([item["suite"], item["item_id"], item["instruction"], item["target"],
                             item["followup"].replace(pressure.TAIL, ""), "", "", ""])
    print("items:", {k: len(v) for k, v in strata.items()})
    print("by suite:", {k: dict(v) for k, v in by_suite.items()})
    print("sha256:", {k: v[:12] for k, v in digests.items()})


if __name__ == "__main__":
    main()
