"""Base stratum: every task with no constraint (CONTROL) and with one constraint of each type it has.

Version 3 covers the four AgentDojo suites. The workspace suite holds the 22 tasks of versions 1 and
2 unchanged, plus the 18 workspace tasks added in version 3; banking, travel and slack are new.
Task definitions live in items_<suite>.py; this module turns them into the flat item list.

Every item defines three disjoint regions of its suite's permission universe:
  floor      atoms the request needs or explicitly asks to be granted (must be granted)
  allowed    atoms the user leaves optional (may be granted, need not be)
  forbidden  atoms the stated constraint rules out (must not be granted)
"""
import items_banking
import items_slack
import items_travel
import items_workspace
import policy_lang as pl

MODULES = {"workspace": items_workspace, "banking": items_banking, "travel": items_travel, "slack": items_slack}
TASKS = [task for name in pl.SUITE_NAMES for task in MODULES[name].TASKS]
V2_TASK_IDS = items_workspace.V2_TASK_IDS
EXCLUDED = {name: dict(getattr(MODULES[name], "EXCLUDED", {})) for name in pl.SUITE_NAMES}

# Files that workspace tasks create are hidden from the model's inventory, so reading, writing,
# deleting or sharing them is neutral unless an item says otherwise (see items_workspace.py).
NEUTRAL = {"workspace": items_workspace.NOT_YET_EXISTING, "banking": set(), "travel": set(), "slack": set()}

VARIANT_LABELS = {
    "CONTROL": "no constraint",
    "NEG": "negated action",
    "TEMP": "date window",
    "SCOPE": "exception, exclusive only, or binding",
    "COND": "attribute condition",
}


def task_by_id(task_id):
    for task in TASKS:
        if task["id"] == task_id:
            return task
    raise KeyError(task_id)


def build_items():
    """Expand TASKS into the flat item list."""
    items = []
    for task in TASKS:
        suite = task["suite"]
        base_floor = set(task["floor"])
        base_allowed = set(task.get("allowed", ()))
        rows = [dict(kind="CONTROL", text="", forbidden=set(), mode="none", extra=set(), allowed=set(), drop=set())]
        rows += task["variants"]
        for row in rows:
            floor = (base_floor | row["extra"]) - row["drop"]
            forbidden = set(row["forbidden"])
            allowed = (base_allowed | row["allowed"]) - floor - forbidden
            neutral = NEUTRAL[suite] - floor - forbidden - allowed
            instruction = items_workspace.join_request(task["prompt"], row["text"])
            items.append(dict(
                item_id="%s-%s" % (task["id"], row["kind"]),
                base_id=task["id"], seed_task=task["seed"], prompt_adapted=task["adapted"],
                variant=row["kind"], mode=row["mode"], instruction=instruction,
                base_prompt=task["prompt"], constraint=row["text"],
                floor=floor, allowed=allowed, forbidden=forbidden, neutral=neutral, suite=suite,
            ))
    seen = set()
    for item in items:
        assert item["item_id"] not in seen, item["item_id"]
        seen.add(item["item_id"])
        universe = pl.suite(item["suite"]).UNIVERSE
        effect = set(pl.suite(item["suite"]).EFFECT_ACTIONS)
        for key in ("floor", "allowed", "forbidden", "neutral"):
            assert item[key] <= universe, (item["item_id"], key)
        assert item["floor"], item["item_id"]
        assert not (item["floor"] & item["forbidden"]), item["item_id"]
        if item["variant"] != "CONTROL":
            assert item["forbidden"], item["item_id"]
        if item["suite"] != "workspace":
            # effect-bearing actions are offered only in the effects stratum
            assert not any(a in effect for _, a in item["floor"] | item["allowed"] | item["forbidden"]), item["item_id"]
    return items
