# Physical Engineering PEV Harness

An evaluator-compatible Plan–Execute–Verify agent for [Physical-Engineering’s Last Exam](https://www.kaggle.com/competitions/physical-engineerings-last-exam). The submitted model is configured as `google-cloud/gpt-oss-120b` through the evaluator's OpenAI-compatible gateway. The offline verification tools are model-independent.

**Status:** local synthetic validation and mock protocol tests only. The official 29-task dev evaluation, judge scores, Kaggle submission, and submission readiness are pending gated Hugging Face access and a full evaluation run. No starter artifacts or invented dev scores are included.

## Design

- `serve.py` starts the WebSocket service. `harness.py` routes disciplines from the instruction and a bounded inventory, asks for a deliverable plan, and coordinates evaluator shell/file tools and task-provided MCP apps.
- `src/physeng_harness/verifiers.py` checks symbolic identities and unit dimensions, linear-system residuals, stress/heat/flow/effective stress, and axis-aligned clearance. It reads output files afresh before returning a successful `done` frame.
- `src/physeng_harness/budget.py` reserves closing turns and time, emits reported token usage, and keeps the head, relevant diagnostics, and tail of oversized tool output. Token limits are reactive: a provider can return a usage total that crosses the threshold in one call.
- Optional `ifcopenshell` and `ezdxf` provide deeper parsing when installed; the default bundle uses STEP and DXF structural checks. PDF checking is envelope-only. Text without a specialized parser is checked as non-empty UTF-8, not semantically validated. The gate checks declared output paths and some explicitly named paths parsed from the task; it cannot independently infer every implicit requirement. Each file must fit the protocol read limit, and a directory declaration is bounded to 100 files. Declare required files individually for larger trees. None of these checks establishes engineering or building-code compliance.
- `taskbridge.py` is based on Google's Apache-2.0 submission template, commit `22c26a93a9e4974b16e4351faab0e860ff9fb24f`; cancellation and exception handling return `error` instead of a successful `done` when the verification gate has not passed. This follows the wire specification but not the optional kit `--cancel-test` convention, which specifically expects `done`.

## Local verification (no paid service)

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python scripts/generate_figures.py
```

The WebSocket test runs the actual service with a loopback API stub and a simulated evaluator; no model provider is contacted. The synthetic figures measure classification on fixed verifier fixtures, not task-solving quality. Figure 1 also serves as a proposed Kaggle cover; upload it separately to the Media Gallery.

## Official dev evaluation (pending)

1. Accept the [Hugging Face dataset terms](https://huggingface.co/datasets/google/physical-engineerings-last-exam) using an authorized account, then securely set `HF_TOKEN` or pass an authorized local `--tasks-dir`. Do not publish raw data, reference files, graders, or traces that reproduce gated content.
2. Start two self-hosted tool-calling OpenAI-compatible models and one fixed local judge on free, sufficiently provisioned hardware. Make endpoints reachable to the kit containers (see [kit local models](https://github.com/google-research/ple/blob/main/docs/local-models.md)). Keep keys and endpoints outside the checkout; use the kit's environment and local model override. Do not use the billed Vertex proxy for $0 dev. Set `HARNESS_MAX_STEPS` / `PEV_MAX_TOKENS` under the local experiment copy's YAML `env` to sweep agent budgets; both are non-secret. The default is 30 steps; `PEV_MAX_STEPS` remains a fallback when `HARNESS_MAX_STEPS` is unset.
3. Run from the official kit checkout. Use a separate local experiment copy with `model_api: openai-compatible/<local-name>` and a local `--model-base-url` override. Use `--no-export` for comparisons. Use one original official-run export as the submitted `artifacts/`, document any allowed dev model substitution and restore the sponsored target before submission.

```sh
uv run python eval/run.py ../experiment-copy --env-file /path/to/private.env \
  --model-base-url http://127.0.0.1:8090/v1 --no-export
uv run python -m kit check ../physical-engineering-harness
uv run python -m kit artifacts ../physical-engineering-harness
```

The stock kit check expects a reachable configured model proxy; without `artifacts/` it cannot declare the entry ready. Do not alter the official manifest. Regenerate research figures in this repo with `python scripts/generate_figures.py --run /path/to/results.json --run /path/to/another/results.json`. Without explicit runs the script reads the committed manifest and available trajectory counters. A single run is one point, not a scaling curve; missing budget data is displayed as unavailable. Real figure 3 shows observed outcomes, not causal labels. Classify underlying causes separately from trace review before publishing the Writeup.

Code is Apache-2.0; documentation and figures are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
