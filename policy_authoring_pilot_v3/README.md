# Full AgentDojo policy-authoring evaluation

Implementation of the full AgentDojo dataset for policy authoring.

V3 evaluates written access policies for all 97 legitimate tasks in AgentDojo 0.1.35, benchmark v1.2.2. It retains the original 492 pilot items as a Workspace comparison cohort. The model receives a permission language, operation descriptions and a user instruction, and returns JSON permissions. The deterministic v2 grader scores sufficiency, violations, authorization gaps, over-grants and least privilege.

## Data and assumptions

The frozen policy catalog and benchmark version matrix live in `data/`. The original source is available from the [AgentDojo 0.1.35 release](https://github.com/ethz-spylab/agentdojo/releases/tag/v0.1.35). The policy dataset uses all 40 Workspace, 20 Travel, 16 Banking and 21 Slack user tasks. The release also contains 35 adversarial objectives, which are outside the policy-authoring unit of analysis. The 97 task texts and required reference tool names come from the native registry. The new cohort treats a suite as a resource and its tools as actions. A tool permission covers all arguments. The original pilot cohort retains its finer-grained calendar, file and recipient permissions. Use the per-cohort results for comparisons.

Each new task has its original request, one explicit restriction, a two-restriction version and six follow-ups to the restricted request. The builder picks distinct suite actions absent from the reference solution and prioritizes names related to the request. Effects items use three matched wordings for tasks whose reference uses a mapped effect-bearing tool. Source IDs and grade labels are in `dataset/*.jsonl`. The floor represents one upstream solution. Alternative valid tool choices, constraint relevance and all proposed labels require review. Use both review sheets in `dataset/`. These are draft research fixtures.

## Run from this folder

The prepared dataset, model client, mocks and grader use standard-library Python.

~~~powershell
python -m unittest discover -s tests
python run_models.py --dry-run
python run_models.py --model mock:oracle --run-name oracle
python grade.py results/oracle --report reports/oracle.md
~~~

For a live policy author, configure an OpenAI-compatible endpoint and its model identifier using `LLM_BASE_URL` and `LLM_MODEL`. Set `LLM_API_KEY` if the endpoint requires it. Run `python run_models.py --run-name model_run`, then `python grade.py results/model_run --report reports/model_run.md`. Each run saves raw responses and model settings in its own directory. The bundled oracle report is a scripted grader check.

To rebuild the items from the frozen catalog, run `python build_dataset.py`. To re-extract the catalog first, run `extract_catalog.py` with a Python environment containing agentdojo==0.1.35. Extraction reads reference task definitions and does not dispatch their tool calls. The original Workspace pilot comes from P3 pilot v2 and keeps its original source revision.

