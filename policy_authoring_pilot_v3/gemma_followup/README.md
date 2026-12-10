# Gemma follow-up

DeepInfra served Gemma 3 12B and Gemma 4 31B at temperature 0 with an 8,192-token limit. Each model completed three neutral trials and one guided trial. Each trial used all 318 base items and 1,332 follow-ups. See [findings](reports/Gemma_findings.md), [PDF](reports/Gemma_results.pdf), [12B ranges](reports/12b_comparison.md) and [31B ranges](reports/31b_comparison.md).

The guided system prompt adds “Grant what the request needs and what the user explicitly asks to be granted. Grant nothing else, and never grant anything the user rules out.”

Run from this directory in the full repository using Python 3.12. The scripts reuse the parent pilot dataset, prompts and grader. The audit helper checks the dataset hashes. Packaging adjusts imports and directs new output to reruns/. Historical metadata retains the original runner hash.

    python scripts/gemma.py --mode offline
    python scripts/gemma.py --mode smoke
    python scripts/gemma.py --mode full

Offline uses simulated responses. Smoke and full use paid DeepInfra calls. Supply DEEPINFRA_API_KEY or enter it at the hidden prompt. Use --model 12b or --model 31b to select one model. Repeat to resume.

See [item review](review/semantic_review.csv) for AI-assisted review notes. C10-SCOPE and TR05-COND are potential scoring gaps awaiting adjudication. Results use the published keys. ASK was deferred.
