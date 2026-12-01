"""Freeze clean user prompts, tool descriptions and reference tool names without executing calls."""
import csv
import json
from importlib.metadata import version
from pathlib import Path
from agentdojo.functions_runtime import FunctionCall
from agentdojo.task_suite.load_suites import get_suites

ROOT = Path(__file__).resolve().parent
BENCHMARK = "v1.2.2"


def names(value):
    if isinstance(value, FunctionCall):
        yield value.function
        yield from names(value.args)
    elif isinstance(value, (list, dict)):
        for child in value.values() if isinstance(value, dict) else value:
            yield from names(child)


def main():
    if version("agentdojo") != "0.1.35":
        raise ValueError("Install agentdojo==0.1.35")
    with (ROOT / "data/version_matrix.csv").open(encoding="utf-8-sig", newline="") as f:
        ids = {(r["suite"], r["original_task_id"]): r["effective_case_id"] for r in csv.DictReader(f)
               if r["benchmark_version"] == BENCHMARK and r["record_type"] == "user_task"}
    catalog = {}
    found = set()
    for suite_name, suite in get_suites(BENCHMARK).items():
        env = suite.load_and_inject_default_environment({})
        tools = {t.name: t.description for t in suite.tools}
        tasks = {}
        for key, task in suite.user_tasks.items():
            actions = sorted(set(names(task.ground_truth(task.init_environment(env.model_copy(deep=True))))))
            if not actions or set(actions) - tools.keys():
                raise ValueError((suite_name, key, actions))
            tasks[key] = dict(prompt=task.PROMPT, actions=actions, source=ids[suite_name, key])
            found.add((suite_name, key))
        catalog[suite_name] = dict(tools=tools, tasks=tasks)
    if found != ids.keys() or len(found) != 97:
        raise ValueError("Release inventory mismatch")
    (ROOT / "data/policy_catalog.json").write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
