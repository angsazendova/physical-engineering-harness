# Local T4 dev-set comparison

This is a research comparison, not a submission export or an official dev score. The submitted manifest remains `google-cloud/gpt-oss-120b`. Keep the gated dataset, evaluator logs, prompts, grader files, and deliverables outside this repository.

| Role | Ollama tag | Model ID | Quantization |
| --- | --- | --- | --- |
| Solver A | `qwen2.5:7b` | `845dbda0ea48` | Q4_K_M |
| Solver B | `llama3.1:8b` | `46e0c10c039e` | Q4_K_M |
| Judge for both | `qwen2.5vl:7b` | `5ced39dfa4ba` | Q4_K_M |

The judge is a local vision-capable proxy for the leaderboard's Claude Opus 5.5, not a reproduction of it. The kit runs its own rubric and deterministic checks; only the model answering rubric requests changes. We chose a separate judge that can accept images of rendered pages. There is still potential shared-family bias with Solver A, and the local judge was not calibrated against Opus.

Both solvers and the judge were verified at `100% GPU` in `ollama ps`. The judge correctly identified a synthetic red image through Ollama's OpenAI-compatible endpoint. These are inference smoke checks, not dev scores. The full benchmark results are pending; Figures 2 and 3 still show synthetic fixtures.

### Reproduce

- Harness: `4c73987c19d781ce9010e7366aacd27e36edae1a`
- [Official kit](https://github.com/google-research/ple): `5cf736f8b6e6f28eea71cae52de0c3bedaa88fa2`; Harbor 0.20.0 with `websockets`, Docker amd64.
- [Gated dataset](https://huggingface.co/datasets/google/physical-engineerings-last-exam): `cff3e546812e6528c2671ee3a513136254361d78`, restricted to the 29 IDs in the kit's `eval/dev_set.yaml`. Accept the dataset terms and use your own authorized read token. Use the resolved cache's `tasks/` directory (not its parent), or an authorized sparse Git/LFS checkout at that revision.
- One NVIDIA Tesla T4 (15,360 MiB), driver 580.196.07, Ollama 0.40.23. One trial at a time; 16,384-token Ollama context, one parallel request and at most one loaded model. No seed or sampling override. Harness defaults: 30 turns and 140,000 reported tokens per task; the smaller inference context is a separate limit.

With the repos side by side and your shell at the kit root, create two local copies. Edit only their manifests as shown; do not touch the submission manifest.

```sh
uv tool install harbor==0.20.0 --with websockets
uv sync
git clone --local ../physical-engineering-harness ../ple-local-qwen
git clone --local ../physical-engineering-harness ../ple-local-llama
git -C ../ple-local-qwen switch --detach 4c73987c19d781ce9010e7366aacd27e36edae1a
git -C ../ple-local-llama switch --detach 4c73987c19d781ce9010e7366aacd27e36edae1a
sed -i '/^model_api:/c\model_api: openai-compatible/qwen2.5:7b\nmodel_base_url: https://llm.example.org/v1' ../ple-local-qwen/submission.yaml
sed -i '/^model_api:/c\model_api: openai-compatible/llama3.1:8b\nmodel_base_url: https://llm.example.org/v1' ../ple-local-llama/submission.yaml
```

Start the Ollama server in a separate shell and verify the model tags with `ollama list`:

```sh
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 OLLAMA_CONTEXT_LENGTH=16384 \
  OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 ollama serve
```

```sh
ollama pull qwen2.5:7b
ollama pull llama3.1:8b
ollama pull qwen2.5vl:7b
export TASKS_DIR=/absolute/path/to/authorized/tasks
export MODEL_API_KEY="$(openssl rand -hex 24)"
export MODEL_SERVER=127.0.0.1:11434 GATE_ADDRESS=:8090
unset MODEL_PROXY_URL MODEL_PROXY_KEY
export JUDGE_API_KEY="$MODEL_API_KEY"
export JUDGE_BASE_URL=http://127.0.0.1:8090/v1 JUDGE_MODEL=qwen2.5vl:7b
caddy run --config sample_submissions/local-model/host/Caddyfile &
gate=$!
trap 'kill "$gate" 2>/dev/null || true' EXIT

for model in qwen llama; do
  PYTHONUNBUFFERED=1 uv run --no-sync python eval/run.py "../ple-local-$model" \
    --tasks-dir "$TASKS_DIR" --model-base-url http://127.0.0.1:8090/v1 \
    --trials 1 --out "runs/t4-$model" --no-export
done
```

The gateway requires the generated in-memory bearer key and makes the otherwise loopback-only Ollama server reachable from the kit containers. It is not a public service. Keep `runs/` private. Publish only reviewed result metadata, not the task folders or run artifacts. Scores are normalized to the 29-task denominator; unmeasured tasks contribute zero to the kit mean and are not evidence of solver failure.
