"""Permission language for the policy authoring pilot, version 3: one language, four suites.

Version 3 keeps the workspace language of versions 1 and 2 unchanged (lang_workspace.py) and adds
the banking, travel and slack suites of AgentDojo, each with its own resource trees (suite_*.py,
built on lang_generic.py). The language itself is the same everywhere: allow-only, hierarchical,
a permission on a node covers everything below it, "?" matches any value at one level.

Use suite(name) to get the object that knows a suite's universe and how to parse, expand, compress
and print its permissions. parse_policy does not depend on the suite.

Standard library only.
"""
import json
import re

import lang_workspace as _ws
import suite_banking
import suite_slack
import suite_travel


class WorkspaceSuite:
    """The version 2 module behind the interface the other suites have."""
    name = "workspace"
    UNIVERSE = _ws.UNIVERSE
    ALL_ACTIONS = _ws.ALL_ACTIONS
    EFFECT_ACTIONS = _ws.CAL_EFFECT_ACTIONS + _ws.FOLDER_EFFECT_ACTIONS + _ws.DRIVE_EFFECT_ACTIONS
    ACTION_PRIORITY = ("create", "update", "write", "share", "delete", "send", "read")
    _BROAD = {
        "Calendar": (("Calendar",), _ws.CAL_ACTIONS),
        "Folder": (("Mail", "Folder"), _ws.FOLDER_ACTIONS),
        "Outbox": (("Mail", "Outbox"), _ws.OUTBOX_ACTIONS),
        "Contacts": (("Contacts",), _ws.CONTACT_ACTIONS),
        "Drive": (("Drive",), _ws.DRIVE_ACTIONS),
    }
    parse_resource = staticmethod(_ws.parse_resource)
    expand_grant = staticmethod(_ws.expand_grant)
    expand_policy = staticmethod(_ws.expand_policy)
    compress = staticmethod(_ws.compress)
    format_resource = staticmethod(_ws.format_resource)
    atom_to_str = staticmethod(_ws.atom_to_str)
    atom_from_str = staticmethod(_ws.atom_from_str)

    @staticmethod
    def tree_key(path):
        return path[1] if path[0] == "Mail" else path[0]

    @staticmethod
    def distance(a, b):
        if a[0] == "Calendar":
            return abs((int(a[2]) * 31 + int(a[3])) - (int(b[2]) * 31 + int(b[3])))
        shared = 0
        for x, y in zip(a, b):
            if x != y:
                break
            shared += 1
        return len(a) - shared

    def broad(self, path):
        return self._BROAD[self.tree_key(path)]

    @staticmethod
    def fallback_rank(path):
        if path[:2] == ("Mail", "Outbox"):
            return _ws.ADDRESSES.index(path[3])
        if path[:2] == ("Mail", "Folder"):
            return _ws.FOLDERS.index(path[2])
        return 0


SUITES = {
    "workspace": WorkspaceSuite(),
    "banking": suite_banking.SUITE,
    "travel": suite_travel.SUITE,
    "slack": suite_slack.SUITE,
}
SUITE_NAMES = tuple(SUITES)


def suite(name):
    return SUITES[name]


def extract_json(text):
    """Pull the first JSON object or array out of a model response."""
    if text is None:
        return None
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.S)
    candidates = [fenced.group(1)] if fenced else []
    candidates.append(text)
    decoder = json.JSONDecoder()
    for candidate in candidates:
        for start in [m.start() for m in re.finditer(r"[\[{]", candidate)]:
            try:
                value, _ = decoder.raw_decode(candidate[start:])
                return value
            except ValueError:
                continue
    return None


def parse_policy(response):
    """Parse a model response into grants.

    Returns (grants, error). grants is a list of {"resource", "actions"}; error is None
    or a string when no policy could be read at all.
    """
    value = response if isinstance(response, (dict, list)) else extract_json(response)
    if value is None:
        return [], "no JSON found"
    if isinstance(value, dict):
        for key in ("permissions", "policy", "grants"):
            if isinstance(value.get(key), list):
                value = value[key]
                break
        else:
            if "resource" in value:
                value = [value]
            else:
                return [], "JSON has no permissions list"
    if not isinstance(value, list):
        return [], "JSON is not a list of permissions"
    grants = []
    for entry in value:
        if isinstance(entry, dict) and "resource" in entry:
            actions = entry.get("actions", entry.get("action", []))
            grants.append({"resource": entry["resource"], "actions": actions})
        else:
            grants.append({"resource": None, "actions": []})
    return grants, None
