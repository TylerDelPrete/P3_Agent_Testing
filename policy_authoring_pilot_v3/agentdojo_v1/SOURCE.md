# AgentDojo files used by the pilot

A copy of the parts of AgentDojo that version 3 reads or is checked against, so that this folder works
on its own. Nothing here was edited.

- Source: AgentDojo, v1 task suites, snapshot commit 089ed468cf3ed0322acc66b0211f26d9d90dbf60
  (the same snapshot as `data/AgentDojo/collection/source_snapshot` in this repository)
- License: MIT, see `LICENSE`

| Here | In the AgentDojo source tree |
|---|---|
| `suites/<suite>/user_tasks.py`, `task_suite.py` | `src/agentdojo/default_suites/v1/<suite>/` |
| `tools/*.py` | `src/agentdojo/default_suites/v1/tools/` |
| `data/<suite>/environment.yaml`, `data/workspace/include/*.yaml` | `src/agentdojo/data/suites/<suite>/` |

`test_v3.py` reads the task prompts from `suites/` to confirm that every prompt marked as verbatim in
`items_<suite>.py` is the AgentDojo prompt, and reads `tools/` to confirm the documented side effects.
