# Run the commercial evaluation

Use Python 3.12 and PowerShell from this folder. Keep the full repository together. The scripts use the parent pilot dataset, prompts and grader. No pip packages are required.

## Read results without spending credits

    python scripts/compare.py
    .\scripts\run_experiments.ps1 -Mode guided -Preview

The first command rebuilds the comparison from saved grades. The second shows the workload. For a simulated grading check use -Mode offline.

## Run new trials (paid)

Set the full chat completions URL for your approved LiteLLM proxy. Enter your virtual key at the hidden prompts or provide LLMPROXY_KEY in the process environment. The proxy must support the model IDs in experiment.py and return LiteLLM cost and key budget headers.

    $env:LLMPROXY_URL = Read-Host "HTTPS chat completions URL"
    .\scripts\run_experiments.ps1 -Mode check
    .\scripts\run_experiments.ps1 -Mode guided -Provider astra -LimitUSD 30
    .\scripts\run_experiments.ps1 -Mode guided -Provider fable -LimitUSD 70
    python scripts/run_astra_neutral.py --run --limit-usd 25
    python scripts/run_fable_neutral.py --run --limit-usd 23

Run one command at a time. Check sends one prompt to each model. Each trial sends up to 1,650 requests before retries. The dollar amounts are example stop thresholds checked after responses. They reset on launch except for Fable neutral, which counts prior checkpoints. Repeat a command to resume. New results stay in scripts/reruns/.

## Optional tools

- Smoke sample: use -Mode smoke instead of -Mode guided.
- Monitor from a second window: run python scripts/monitor_guided.py, python scripts/monitor_neutral.py (Astra), or python scripts/run_fable_neutral.py --monitor.
- Check Fable cache support with python scripts/test_fable_cache.py --run (up to five paid calls). Fable neutral caches the system prompt and first answer, with follow-ups grouped by case.
- After a Fable trial, preview filtered cases with python scripts/retry_fable.py (guided) or python scripts/retry_fable_neutral.py (neutral). Add --run to retry them once. For a second guided round use retry_fable_2.py. Retries cost extra and stay separate. Count only complete, valid policies.
- For Gemma use the [Gemma instructions](../gemma_followup/README.md).

Historical metadata records the original script hashes. These portable copies use a configurable endpoint and separate output paths.
