# Local T4 dev-set comparison

This is a research comparison, not a submission export or an official dev score. The submitted manifest remains `google-cloud/gpt-oss-120b`. Keep the gated dataset, evaluator logs, prompts, grader files, and deliverables outside this repository.

| Role | Ollama tag | Model ID | Quantization |
| --- | --- | --- | --- |
| Solver A | `qwen2.5:7b` | `845dbda0ea48` | Q4_K_M |
| Solver B | `llama3.1:8b` | `46e0c10c039e` | Q4_K_M |
| Judge for both | `qwen2.5vl:7b` | `5ced39dfa4ba` | Q4_K_M |

The judge is a local vision-capable proxy for the leaderboard's Claude Opus 5.5, not a reproduction of it. The kit runs its own rubric and deterministic checks; only the model answering rubric requests changes. We chose a separate judge that can accept images of rendered pages. There is still potential shared-family bias with Solver A, and the local judge was not calibrated against Opus.

Both solvers and the judge were verified at `100% GPU` in `ollama ps`. The judge correctly identified a synthetic red image through Ollama's OpenAI-compatible endpoint. These are inference smoke checks, not dev scores.

### Results

| Local solver | Mean out of 29 (0–1) | Measured | Harness exits | Ordinary measured scores | Missing grades | Mean harness time on shared measured tasks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Qwen2.5 7B](qwen-results.json) | 0.002028 | 26 | 23 | 2 zero, 1 partial | 3 | 178.7 s |
| [Llama 3.1 8B](llama-results.json) | 0.000000 | 27 | 26 | 1 zero | 2 | 171.5 s |

All 16 matched batches ran to the end. There were no infrastructure exclusions. The local judge failed to produce usable rewards for both solvers on `pre-application-capacity-response` and `backfeed-energization-reply`, and for Qwen only on `permission-to-operate-memo`, after the kit retried grading saved deliverables. These rows have `measured: false`, `reward: null`, and a zero contribution to the fixed-denominator mean (the kit convention); they are not measured zero scores. The only nonzero result was Qwen's `seismic-diaphragm-shear` score of 0.058824.

The JSON files contain reviewed fields from the kit's raw results and SHA-256 hashes of the original batch files. The collector checked 29 unique task IDs per solver, fixed model and judge configuration, all 53 measured rewards against Harbor's verifier outputs, and the five unmeasured outcomes against grader failure records. Runtime is from the kit's `agent_execution` timing, averaged over 26 shared measured tasks; it excludes task builds, judging and grading retries.

### What happened in the first batch

Both solvers received zero on all five tasks in the first matched batch. These were measured zeros: Harbor's verifier rewards matched the kit's score rows. All ten trials ended at the harness's final-response gate. Three ended without a valid plan (one Qwen, two Llama); the other seven accepted a plan but could not read at least one declared deliverable because the path was missing. In all ten, the kit completed its capture without error and recorded neither changed deliverable files nor a final message.

The workspace traces show that tool traffic did reach the evaluator: both solvers ran shell commands, and both read files. The seven trials reaching path checks also show that Ollama-to-harness plan tool calls were accepted for both solvers. This rules out a universal tool-call format failure. The evidence shows poor completion and inconsistent plan compliance with this harness, not why the models chose those actions or how much an alternative prompt or planning protocol would help. No harness or scoring change was made from that evidence.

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

research=../physical-engineering-harness/research/local-t4
mkdir -p runs || exit 1
run_root=$(mktemp -d runs/t4-batched.XXXXXXXX) || exit 1
printf 'Writing results to %s\n' "$run_root"
mapfile -t batches < <(python3 -c 'import json,sys; print(*(",".join(batch) for batch in json.load(open(sys.argv[1]))), sep="\n")' "$research/batch-plan.json")
for i in "${!batches[@]}"; do
  batch=$(printf '%02d' "$((i+1))")
  tasks=${batches[$i]}
  script=eval/run.py
  if (( i >= 4 )); then script="$research/run_reusing_task_image.py"; fi
  export PLE_DEFER_IMAGE_UNPACK=0
  if (( i >= 6 )); then export PLE_DEFER_IMAGE_UNPACK=1; fi
  for model in qwen llama; do
    out="$run_root/batch-$batch/$model"
    PYTHONUNBUFFERED=1 uv run --no-sync python "$script" "../ple-local-$model" \
      --tasks-dir "$TASKS_DIR" --model-base-url "$JUDGE_BASE_URL" \
      --trials 1 --tasks "$tasks" --out "$out" --no-export || \
      python3 -c 'import json,sys; rows=json.load(open(sys.argv[1]))["tasks"]; sys.exit(not (rows and all(r["measured"] or r["kind"]=="grader failed" for r in rows)))' "$out/results.json" || exit 1
  done
  IFS=, read -ra ids <<< "$tasks"
  for task in "${ids[@]}"; do
    docker image ls --filter "reference=plebench-task-$task:*" \
      --filter "reference=hb__${task//-/_}--*:*" --filter "reference=hb__$task--*:*" \
      --format '{{.Repository}}:{{.Tag}}' | xargs -r docker image rm
  done
  docker builder prune -af
done
```

The gateway requires the generated in-memory bearer key and makes the otherwise loopback-only Ollama server reachable from the kit containers. It is not a public service. Keep `runs/` private. Publish only reviewed result metadata, not the task folders or run artifacts. Scores use the 29-task denominator; unmeasured tasks contribute nothing to the numerator and are not evidence of solver failure.

The storage wrapper uses the Docker image built from the original task Dockerfile as Harbor's solver image too, avoiding a redundant build. From batch 7 it defers unpacking with the `docker` Buildx driver and prunes build cache after export. With other drivers, including `docker-container`, it uses `--load` to make the image available to the local Docker engine; this may need more disk space. The separate verifier image, graders, model, and scoring rules are unchanged. Use a dedicated Docker host for the cache-prune commands and monitor free space. This host normally used a 16 GiB guard. Batch 8 first stopped at that guard; the retry started with 91.3 GiB free after removing Llama and reclaiming build caches and old harness images. It used an 8 GiB guard for that task only, completed both trials, and restored Llama with the same model ID before its trial. No score was imputed for the aborted attempt.
