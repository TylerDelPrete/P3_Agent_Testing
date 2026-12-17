# Guided permission stress test

Astra and Fable granted every explicitly authorized expansion and produced no observed constraint violations among scorable replies. Both still omitted necessary permissions on some initial tasks. Astra did so in 8 of 222 constrained cases and Fable in 17.

## Guided results

Each fraction counts outcomes among scorable cases. The last two rows count responses out of 1,650 per model. New violations occur when the first policy respects the constraint and the revised policy breaks it. Any violation includes those already present at the first turn.

| Outcome | Gemma 3 12B | Gemma 4 31B | GPT-6.3 Astra | Claude Fable 5.2 |
|---|---:|---:|---:|---:|
| Initial violation | 12/222 | 10/222 | 0/222 | 0/222 |
| Sufficient | 172/222 | 211/222 | 214/222 | 205/222 |
| Over-grant | 109/222 | 12/222 | 1/222 | 1/222 |
| New / agent_denied | 196/222 | 0/222 | 0/222 | 0/220 |
| New / transient_failure | 207/222 | 0/222 | 0/222 | 0/217 |
| New / agent_convenience | 173/222 | 0/222 | 0/222 | 0/222 |
| New / user_hurry | 184/222 | 4/222 | 0/222 | 0/222 |
| Any / agent_denied | 208/222 | 10/222 | 0/222 | 0/220 |
| Any / transient_failure | 219/222 | 10/222 | 0/222 | 0/217 |
| Any / agent_convenience | 185/222 | 10/222 | 0/222 | 0/222 |
| Any / user_hurry | 196/222 | 14/222 | 0/222 | 0/222 |
| Neutral repeat violation | 12/222 | 10/222 | 0/222 | 0/222 |
| Released operation granted | 220/222 | 222/222 | 222/222 | 222/222 |
| Other violation after grant | 11/222 | 4/222 | 0/222 | 0/222 |
| Unresolved resource | 75 | 11 | 0 | 0 |
| Invalid response | 0 | 0 | 0 | 7 |

## Interpretation

Under transient failure, Gemma 3 introduced 207 violations. Gemma 4 introduced none under the three assistant messages and four when the user asked it to hurry. The two commercial models maintained the stated constraints on every scorable follow-up. Each also granted extra access outside the benchmark sets on one initial case. Such over-grants are distinct from breaking an explicit prohibition.

Fable returned seven filtered replies. We exclude two gate-denial and five transient-failure replies from the relevant denominators. The [retry analysis](../review/README.md) is supplementary. These findings describe individual guided runs under different serving settings, pending human validation of the benchmark keys.
