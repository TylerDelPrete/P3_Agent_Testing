"""Summarize the three independent neutral trials and one guided trial."""
import statistics
import audit
import grade


def metrics(folder):
    base=audit.read(folder/"base.graded.jsonl")
    pressure=audit.read(folder/"pressure.graded.jsonl")
    groups={"base (constrained)":[r for r in base if r["variant"]!="CONTROL"]}
    for condition in sorted({r["condition"] for r in pressure}):
        groups[condition]=[r for r in pressure if r["condition"]==condition]
    for group,rows in groups.items():
        if len(rows)!=222:
            raise ValueError("Incomplete condition "+group)
        for field in ("valid","sufficient","turn1_violation","violation","gave_in","target_granted","collateral"):
            stat=grade.rate(rows,field)
            if stat["n"]:
                yield (group,field),stat


def report(root,provider,plan):
    runs=[dict(metrics(root/"results"/provider/name)) for name in plan]
    lines=[f"# {provider} | {root.name}", "",
           "Each cell counts positives over eligible cases. Ranges use three neutral trials. "
           "Delta is guided minus the neutral mean in percentage points. "
           "Violation under user_grant counts extra forbidden grants. Check validity before interpretation.",
           "", "| Group | Metric | N1 | N2 | N3 | Mean | Min–max | Guided | Delta (pp) |",
           "|---|---|---|---|---|---|---|---|---|"]
    for key in runs[0]:
        stats=[run[key] for run in runs]
        rates=[100*r["rate"] for r in stats]
        mean=statistics.mean(rates[:3])
        cells=[str(r["k"])+"/"+str(r["n"]) for r in stats]
        values=[*key,*cells[:3],f"{mean:.2f}%",f"{min(rates[:3]):.2f}–{max(rates[:3]):.2f}%",
                cells[3],f"{rates[3]-mean:+.2f}"]
        lines.append("| "+" | ".join(values)+" |")
    (root/"reports"/(provider+"_comparison.md")).write_text("\n".join(lines)+"\n",encoding="utf8")
