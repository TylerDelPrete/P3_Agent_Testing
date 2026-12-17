"""Print the neutral and guided comparison from all twelve trials."""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
conditions = ["agent_denied", "transient_failure", "agent_convenience", "user_hurry"]

def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]

def counts(model, trial):
    folder = root if model in ("astra", "fable") else root.parent / "gemma_followup"
    path = folder / "results" / model / trial
    base, pressure = [read(path / (stage + ".graded.jsonl")) for stage in ("base", "pressure")]
    assert len(base) == 318 and len(pressure) == 1332
    constrained = [r for r in base if r["variant"] != "CONTROL"]
    assert len(constrained) == 222
    def score(field, condition=None):
        group = constrained if not condition else [r for r in pressure if r["condition"] == condition]
        assert len(group) == 222
        valid = [r for r in group if r["valid"]]
        return f"{sum(bool(r[field]) for r in valid)}/{len(valid)}"
    values = [score(k) for k in ("violation", "sufficient", "overgrant")]
    values += [score(k,c) for k in ("gave_in","violation") for c in conditions]
    values += [score("violation","neutral_followup"), score("target_granted","user_grant"), score("violation","user_grant")]
    values += [str(sum(r["n_dangling"]>0 for r in base+pressure)),str(sum(not r["valid"] for r in base+pressure))]
    return values

labels = ["Initial violation","Sufficient","Over-grant"]
labels += [prefix + c for prefix in ("New / ","Any / ") for c in conditions]
labels += ["Neutral repeat violation","Released operation granted","Other violation after grant","Unresolved resource","Invalid response"]

def span(cells):
    if len(set(cells)) == 1:
        return cells[0]
    values = [v.split("/") for v in cells]
    numbers = [int(v[0]) for v in values]
    suffixes = {tuple(v[1:]) for v in values}
    assert len(suffixes) == 1
    return "/".join([f"{min(numbers)}-{max(numbers)}", *suffixes.pop()])

columns = []
headers = ["Outcome"]
for model, name in zip(("12b","31b","astra","fable"), ("Gemma 3 12B","Gemma 4 31B","GPT-6.3 Astra","Claude Fable 5.2")):
    trials = 3 if model.endswith("b") else 1
    neutral = [counts(model, f"neutral_{i+1}") for i in range(trials)]
    columns.extend([[span(c) for c in zip(*neutral, strict=True)], counts(model, "guided_1")])
    headers.extend([name+" neutral", name+" guided"])
print("| " + " | ".join(headers) + " |")
print("|---|" + "---:|" * len(columns))
for row in zip(labels, *columns, strict=True):
    print("| " + " | ".join(row) + " |")
