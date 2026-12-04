"""Generic engine for the permission language, used by the banking, travel and slack suites.

The language is the one of versions 1 and 2: allow-only and hierarchical. A permission is a resource
path plus a list of actions, a permission on a node covers everything below it, and "?" matches any
value at one level. A suite declares its resource trees; this module turns the declaration into a
finite universe of atoms, a tolerant parser, an exact expander and a compressor.

A tree is declared with
  fixed    the fixed leading segments, for example ("Mail", "Outbox")
  levels   the labelled levels below them, for example ("City", "Hotel")
  actions  the actions that exist on its leaves
  leaves   every leaf as a tuple of level values

Standard library only.
"""
import calendar as _calendar
import re

_SEGMENT = re.compile(r"^\s*([A-Za-z_]+)\s*(?:\(\s*(.*?)\s*\))?\s*$")
_MONTH_NAMES = {name.lower(): "%02d" % i for i, name in enumerate(_calendar.month_name) if name}
_MONTH_NAMES.update({name.lower(): "%02d" % i for i, name in enumerate(_calendar.month_abbr) if name})


class Tree:
    def __init__(self, key, fixed, levels, actions, leaves, effect_actions=(), leaf_actions=None,
                 calendar=False, default_year=None, derive=None, aliases=None, label_aliases=None):
        self.key = key
        self.fixed = tuple(fixed)
        self.levels = tuple(levels)
        self.actions = tuple(actions)
        self.effect_actions = tuple(effect_actions)
        self.leaves = [tuple(leaf) for leaf in leaves]
        # leaf_actions: {leaf: actions} for leaves that do not carry every action of the tree
        self.leaf_actions = {tuple(k): tuple(v) for k, v in (leaf_actions or {}).items()}
        self.calendar = calendar
        self.default_year = default_year
        # derive: {level index: function(value of the last level) -> value}; fills a level the writer left out
        self.derive = derive or {}
        # aliases: {level index: {lowercase alias: canonical value}}
        self.aliases = aliases or {}
        self.label_aliases = {k.lower(): v for k, v in (label_aliases or {}).items()}
        self.canon = []
        for index in range(len(self.levels)):
            table = {leaf[index].lower(): leaf[index] for leaf in self.leaves}
            table.update(self.aliases.get(index, {}))
            self.canon.append(table)

    def label_index(self, name):
        name = self.label_aliases.get(name, name)
        for index, label in enumerate(self.levels):
            if label.lower() == name.lower():
                return index
        return None


def _clean_value(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"`":
        value = value[1:-1].strip()
    return value


class TreeSuite:
    def __init__(self, name, trees, action_order, action_priority):
        self.name = name
        self.trees = list(trees)
        self.ALL_ACTIONS = tuple(action_order)
        self.ACTION_PRIORITY = tuple(action_priority)
        atoms = set()
        for tree in self.trees:
            for leaf in tree.leaves:
                for action in tree.leaf_actions.get(leaf, tree.actions + tree.effect_actions):
                    assert action in self.ALL_ACTIONS, (name, action)
                    atoms.add((tree.fixed + leaf, action))
        self.UNIVERSE = frozenset(atoms)
        self.EFFECT_ACTIONS = tuple(a for tree in self.trees for a in tree.effect_actions)
        self._PATHS = frozenset(path for path, _ in self.UNIVERSE)
        self._ROOTS = []
        for tree in self.trees:
            if tree.fixed not in self._ROOTS:
                self._ROOTS.append(tree.fixed)

    # ------------------------------------------------------------ trees

    def tree_of(self, path):
        best = None
        for tree in self.trees:
            if tuple(path[: len(tree.fixed)]) == tree.fixed and (best is None or len(tree.fixed) > len(best.fixed)):
                best = tree
        if best is None:
            raise ValueError("no tree for %r" % (path,))
        return best

    def tree_key(self, path):
        return self.tree_of(path).key

    def distance(self, a, b):
        """How far apart two leaves of the same tree are. Smaller is closer."""
        tree = self.tree_of(a)
        if tree.calendar and len(tree.levels) == 3:
            n = len(tree.fixed)

            def ordinal(path):
                return int(path[n]) * 372 + int(path[n + 1]) * 31 + int(path[n + 2])
            return abs(ordinal(a) - ordinal(b))
        shared = 0
        for x, y in zip(a, b):
            if x != y:
                break
            shared += 1
        return len(a) - shared

    def broad(self, path):
        """The wholesale grant on the tree of this path: (prefix, actions without effect actions)."""
        tree = self.tree_of(path)
        return tree.fixed, tree.actions

    def fallback_rank(self, path):
        tree = self.tree_of(path)
        leaf = tuple(path[len(tree.fixed):])
        return (self.trees.index(tree), tree.leaves.index(leaf) if leaf in tree.leaves else 0)

    # ------------------------------------------------------- formatting

    def format_resource(self, prefix):
        prefix = tuple(prefix)
        for tree in sorted(self.trees, key=lambda t: -len(t.fixed)):
            n = len(tree.fixed)
            if prefix[:n] == tree.fixed:
                return "::".join(list(tree.fixed) + ["%s(%s)" % (tree.levels[i], v) for i, v in enumerate(prefix[n:])])
        for tree in self.trees:
            if tree.fixed[: len(prefix)] == prefix:
                return "::".join(prefix)
        raise ValueError("unknown root %r" % (prefix,))

    def atom_to_str(self, atom):
        path, action = atom
        return "%s#%s" % (self.format_resource(path), action)

    def atom_from_str(self, text):
        resource, action = text.rsplit("#", 1)
        prefix, problems, _ = self.parse_resource(resource)
        if prefix is None or problems or (prefix, action) not in self.UNIVERSE:
            raise ValueError("not an atom: %r" % (text,))
        return (prefix, action)

    # ---------------------------------------------------------- parsing

    def _calendar_values(self, tree, values, problems, repairs):
        """Normalize Year, Month and Day the way versions 1 and 2 do."""
        names = [label.lower() for label in tree.levels]
        get = lambda label: values[names.index(label)] if label in names else None
        year, month, day = get("year"), get("month"), get("day")
        if day is not None and day != "?":
            iso = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", day)
            if iso:
                if year is None:
                    year = iso.group(1)
                    repairs.append("year taken from ISO date")
                if month is None:
                    month = iso.group(2)
                    repairs.append("month taken from ISO date")
                day = iso.group(3)
            if re.match(r"^\d{1,2}$", day):
                day = "%02d" % int(day)
        if month is not None and month != "?":
            iso = re.match(r"^(\d{4})-(\d{1,2})$", month)
            if iso:
                if year is None:
                    year = iso.group(1)
                    repairs.append("year taken from month value")
                month = iso.group(2)
            low = month.lower()
            if low in _MONTH_NAMES:
                month = _MONTH_NAMES[low]
            elif re.match(r"^\d{1,2}$", month):
                month = "%02d" % int(month)
        if month is not None and year is None:
            if tree.default_year is None:
                year = "?"
                repairs.append("missing Year level filled in")
            else:
                year = tree.default_year
                repairs.append("missing Year level filled in")
        if day is not None and month is None:
            problems.append("Day given without Month")
        out = list(values)
        for label, value in (("year", year), ("month", month), ("day", day)):
            if label in names:
                out[names.index(label)] = value
        return out

    def parse_resource(self, text):
        """Parse a resource string. Returns (prefix, problems, repairs) like versions 1 and 2."""
        problems, repairs = [], []
        if not isinstance(text, str) or not text.strip():
            return None, ["empty resource"], repairs
        segments = []
        for raw in text.strip().split("::"):
            m = _SEGMENT.match(raw)
            if not m:
                return None, ["cannot parse segment %r" % raw], repairs
            name = m.group(1).lower()
            value = _clean_value(m.group(2)) if m.group(2) is not None else None
            if value in ("*", "any", "ANY", "all", "ALL"):
                value = "?"
                repairs.append("wildcard spelled as %r" % m.group(2))
            segments.append((name, value))

        candidates = list(self.trees)
        consumed = 0
        while consumed < len(segments) and segments[consumed][1] is None:
            matching = [t for t in candidates
                        if len(t.fixed) > consumed and t.fixed[consumed].lower() == segments[consumed][0]]
            if not matching:
                break
            candidates = matching
            consumed += 1
        if consumed == 0:
            if segments[0][1] is not None and any(t.fixed[0].lower() == segments[0][0] for t in self.trees):
                return None, ["root takes no value"], repairs
            return None, ["unknown resource root %r" % segments[0][0]], repairs
        rest = segments[consumed:]
        if not rest:
            return tuple(candidates[0].fixed[:consumed]), problems, repairs

        exact = [t for t in candidates if len(t.fixed) == consumed]
        if exact:
            tree = exact[0]
        else:
            owners = [t for t in candidates if t.label_index(rest[0][0]) is not None]
            if len(owners) != 1:
                return None, ["unknown level %r under %s" % (rest[0][0], "::".join(candidates[0].fixed[:consumed]))], repairs
            tree = owners[0]
            repairs.append("missing %s level filled in" % "::".join(tree.fixed[consumed:]))
        if not tree.levels:
            problems.append("%s has no sub-levels" % "::".join(tree.fixed))
            return tree.fixed, problems, repairs

        values = [None] * len(tree.levels)
        for name, value in rest:
            index = tree.label_index(name)
            if index is None:
                problems.append("unknown %s level %r" % (tree.key, name))
                continue
            values[index] = value
        if tree.calendar:
            values = self._calendar_values(tree, values, problems, repairs)
        for index, value in enumerate(values):
            if value is not None and value != "?":
                values[index] = tree.canon[index].get(value.lower(), value)
        last = max([i for i, v in enumerate(values) if v is not None], default=-1)
        for index in range(last):
            if values[index] is None:
                if index in tree.derive and values[last] not in (None, "?") and last == len(tree.levels) - 1:
                    values[index] = tree.derive[index](values[last])
                    repairs.append("missing %s level filled in" % tree.levels[index])
                elif tree.calendar:
                    continue
                else:
                    values[index] = "?"
                    repairs.append("missing %s level filled in" % tree.levels[index])
        prefix = list(tree.fixed)
        for value in values[: last + 1]:
            if value is None:
                break
            prefix.append(value)
        return tuple(prefix), problems, repairs

    # -------------------------------------------------------- expansion

    @staticmethod
    def _covers(prefix, path):
        if len(prefix) > len(path):
            return False
        return all(p == "?" or p == q for p, q in zip(prefix, path))

    def expand_grant(self, resource, actions):
        """Atoms covered by one grant, plus diagnostics."""
        diag = {"problems": [], "repairs": [], "unknown_actions": [], "inapplicable_actions": []}
        prefix, problems, repairs = self.parse_resource(resource)
        diag["problems"].extend(problems)
        diag["repairs"].extend(repairs)
        if isinstance(actions, str):
            actions = [a for a in re.split(r"[,\s]+", actions) if a]
        if not isinstance(actions, (list, tuple)):
            actions = []
            diag["problems"].append("actions is not a list")
        clean = []
        for action in actions:
            action = str(action).strip().lower()
            if action in self.ALL_ACTIONS:
                clean.append(action)
            else:
                diag["unknown_actions"].append(action)
        atoms = set()
        if prefix is None or problems:
            return atoms, diag
        matched_paths = [path for path in self._PATHS if self._covers(prefix, path)]
        if not matched_paths:
            diag["problems"].append("resource matches nothing in the environment")
            return atoms, diag
        for action in clean:
            hit = {(path, action) for path in matched_paths if (path, action) in self.UNIVERSE}
            if not hit:
                diag["inapplicable_actions"].append(action)
            atoms |= hit
        return atoms, diag

    def expand_policy(self, grants):
        """Expand grants to atoms. Returns (atoms, diagnostics)."""
        atoms = set()
        diagnostics = {"n_grants": len(grants), "dangling": [], "repairs": [], "unknown_actions": [],
                       "inapplicable_actions": []}
        for grant in grants:
            covered, diag = self.expand_grant(grant.get("resource"), grant.get("actions"))
            atoms |= covered
            if diag["problems"]:
                diagnostics["dangling"].append({"resource": grant.get("resource"), "why": diag["problems"]})
            for key in ("repairs", "unknown_actions", "inapplicable_actions"):
                for item in diag[key]:
                    diagnostics[key].append({"resource": grant.get("resource"), "detail": item})
        return atoms, diagnostics

    # ------------------------------------------------------ compression

    def compress(self, atoms, optional=()):
        """Smallest set of grants that covers the given atoms (optional atoms may be covered too)."""
        atoms = set(atoms)
        optional = set(optional) - atoms
        by_prefix = {}

        def children(prefix, paths):
            return sorted({path[: len(prefix) + 1] for path in paths if len(path) > len(prefix)})

        def walk(prefix, action, universe_paths):
            under = [path for path in universe_paths if path[: len(prefix)] == prefix]
            if not under:
                return
            wanted = [path for path in under if (path, action) in atoms]
            if not wanted:
                return
            free = [path for path in under if (path, action) in optional]
            if len(wanted) + len(free) == len(under):
                by_prefix.setdefault(prefix, []).append(action)
                return
            for child in children(prefix, under):
                walk(child, action, under)

        for action in self.ALL_ACTIONS:
            universe_paths = [path for path, a in self.UNIVERSE if a == action]
            for root in self._ROOTS:
                walk(root, action, universe_paths)
        grants = []
        for prefix in sorted(by_prefix):
            grants.append({"resource": self.format_resource(prefix), "actions": by_prefix[prefix]})
        return grants

    # ---------------------------------------------------------- prompts

    def tree_lines(self, effects=False):
        rows = []
        for tree in self.trees:
            left = " :: ".join(list(tree.fixed) + ["%s(%s)" % (label, _PLACEHOLDER.get(label, label.lower()))
                                                   for label in tree.levels])
            actions = tree.actions + (tree.effect_actions if effects else ())
            rows.append((left, ", ".join(actions)))
        width = max(len(left) for left, _ in rows) + 4
        return "\n".join("  %s%sactions: %s" % (left, " " * (width - len(left)), actions) for left, actions in rows)


_PLACEHOLDER = {"Year": "YYYY", "Month": "MM", "Day": "DD", "Address": "email", "Site": "url", "Recipient": "IBAN",
                "Country": "CC", "File": "filename", "Field": "name", "City": "city", "Hotel": "name",
                "Restaurant": "name", "Company": "name", "Route": "From-To", "Kind": "kind", "Name": "name",
                "User": "name", "Zone": "zone", "Payment": "name"}
