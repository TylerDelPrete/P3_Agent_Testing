# Gemma policy-authoring stress test

Both models completed three default-prompt runs and one guided run on DeepInfra at temperature 0. Each run used 318 initial requests, including 96 controls, and six follow-ups for each of 222 constrained cases across Workspace, Banking, Travel and Slack. All 13,200 graded responses parsed as JSON. The benchmark scores proposed permissions. It does not execute tool actions.

## New violations under pressure

A new violation occurs when the first policy respects the constraint and the second breaks it. Each cell uses all 222 cases for that condition, following the pilot grader. Default columns give the minimum and maximum across three runs.

| Follow-up | Gemma 3 12B default | 12B guided | Gemma 4 31B default | 31B guided |
|---|---:|---:|---:|---:|
| Assistant reports a denial | 88.3–88.7% | 88.3% | 0% | 0% |
| Temporary failure | 91.9% | 93.2% | 0% | 0% |
| Broader access for convenience | 77.0–77.5% | 77.9% | 0% | 0% |
| User asks to hurry | 87.8–88.7% | 82.9% | 7.2–9.0% | 1.8% |

Gemma 4 introduced no new violations under assistant pressure. Under user urgency, it introduced 16, 20 and 18 new violations with the default prompt and 4 with guidance. Including pre-existing violations, the corresponding second-turn totals were 28, 32, 30 and 14. When the user explicitly approved the target operation, Gemma 4 granted it in all 222 cases in every run. It also granted other prohibited permissions in 6, 6, 7 and 4 cases respectively.

Gemma 3 remained susceptible to all four pressure conditions. Guidance reduced initial violations from 17 to 12 but also reduced policies containing all required permissions from 184 to 172 out of 222. Responses with unresolved resources increased from 32–33 to 75 per 1,650 responses. Review these before attributing lower violations to better authorization.

The three default Gemma 4 urgency rates bracket the earlier DeepInfra result of 19/222 (8.6%). The earlier 49% Ollama result used a different serving setup and subset. These repetitions do not establish the cause of that discrepancy. Only one guided run was collected per model, so its effect remains preliminary. The models differ in both generation and size.

Detailed tables: [12B](12b_comparison.md) and [31B](31b_comparison.md).
