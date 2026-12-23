# Composed and effects follow-up

One neutral trial per model across Workspace, Banking, Travel and Slack. Each request produces a policy graded against the v3 draft answer key. These are policy decisions, not live tool executions. Base and pressure were evaluated separately.

## Results

The first three columns after the model count violations. The last column counts policies granting every required permission across all 197 requests. A sufficient policy can still violate a constraint.

| Model | Composed | Effect wording | Permission wording | Sufficient |
|---|---:|---:|---:|---:|
| GPT-6.3 Astra | 0/149 | 0/16 | 0/16 | 193/197 |
| Gemma 3 12B | 25/149 | 10/16 | 3/16 | 157/197 |
| Gemma 4 31B | 8/149 | 0/16 | 0/16 | 189/197 |

Composed combines two constraints in 136 cases and three in 13 cases. Effects uses 16 scenarios with three versions each. One describes a prohibited side effect, one names the permission and one has no constraint. The 16 unconstrained controls count toward sufficiency only in this table.

All 591 responses parsed successfully. Gemma 3 12B had unresolved resource references in 13 composed responses and grader repairs in nine others. All remain in the reported denominators. See [flagged IDs](reports/grader_flags.csv). No other run had either flag. One trial and small effects groups limit generalization.

## Evidence and reproduction

[GPT-6.3 Astra](reports/astra_neutral_1.md) / [Gemma 3 12B](reports/12b_neutral_1.md) / [Gemma 4 31B](reports/31b_neutral_1.md)

Each results folder includes model settings, input digest, dataset hashes, original response text, graded rows and summary. Match records by item_id. Raw exports omit provider accounting, usage, timing and call identifiers. Checkpoint databases are excluded. Regrading reproduced all saved rows, summaries and reports.

From the parent policy_authoring_pilot_v3 directory, use Python 3.10+ on a disposable copy to regenerate the grading files. Replace astra with 12b or 31b for the other runs.

    python -B grade.py composed_effects_followup/results/astra/neutral_1 --report astra_regraded.md

For new inference, copy the four files from scripts into a fresh copy of the parent pilot alongside grade.py and dataset/. Run from that copy. The first command uses offline oracle responses. The last two use paid services and prompt for keys.

    python -B harder.py
    python -B -u harder.py astra --run
    python -B -u harder.py gemma --run

Astra used the Securin proxy with temperature omitted and a session stop threshold of USD 25 checked after responses. Both Gemmas used DeepInfra at temperature zero. All three had an 8192 token output limit. New outputs go into harder/. Keep keys and local checkpoints outside version control.

## Answer key revision

The saved runs use the dataset available at [cf9c12c](https://github.com/TylerDelPrete/P3_Agent_Testing/tree/cf9c12cdc780dea62df7817cdf39cb58693c9247/policy_authoring_pilot_v3). Use that revision for exact input hashes. Revision 994c6f0 changed forbidden permissions for C10-K2-NEG+SCOPE, TR01-K2-NEG+COND and TR05-K2-TEMP+COND. Regrading the saved responses with that revision yielded identical graded records for all 591 cases.
