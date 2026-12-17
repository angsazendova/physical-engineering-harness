# A plan is not a pass: verifying physical-engineering agent outputs

**Project Links:** [physical-engineering-harness](https://github.com/angsazendova/physical-engineering-harness)

**Commit SHA:** Not assigned for submission. This is a research draft, not a Stage 1 entry.

**Stage 2 target:** `google-cloud/gpt-oss-120b` (not evaluated here).

**Headline:** A model can write the right file and still leave the evaluator without a verified deliverable. In an official kit smoke task, Qwen wrote the requested file three times but never declared a plan, so the harness declined to report success. That is a protocol-gate failure, not a missing-file failure, and the smoke task is not part of the 29-task dev set.

## 1. Insight & Failure Analysis

Transport success, file validity, and engineering validity are different claims. The harness makes the model name its deliverables, then reads them back before reporting completion. Deterministic checks can reject, for example, a CSV containing a non-finite result. But the plan gate can also reject a correct file if the model neglects the bookkeeping. That trade-off matters for smaller tool-calling models.

On 16 controlled synthetic fixtures, accept-all classified 4/16 correctly. Adding structural, dimensional, and physics checks classified 16/16 correctly. That is an ablation of a fixture classifier with deliberately injected defects, not an estimate of how much verification raises dev-set scores. A task-level causal ablation would hold the solver, judge, task revision, and per-task budget constant while changing only the gate.

The first matched dev batch exposed a different bottleneck. In ten trials, the final gate rejected three attempts without a valid plan and seven whose plan named at least one missing output. Both models successfully used workspace tools, including plan calls in some trials, so a general tool-format incompatibility does not explain the zeros. The kit captured no changed deliverables or final response from those ten trials. These are completion failures, not evidence that the models' engineering calculations were incorrect.

## 2. Engineering Reasoning

A simply supported six-metre beam carrying 12 kN two metres from the left support should have upward reactions of 8 kN and 4 kN. Their sum is 12 kN, and the moment about the left support is 24 kN·m in both directions. A 7 kN / 5 kN answer passes the first check but fails the second. A licensed engineer would also confirm the load case, support idealization, drawing revisions, serviceability, and governing specifications. The residual tool checks a model the agent supplied; it does not establish that those assumptions were correct.

The beam is a synthetic example. In the dev run, the harness applied a simpler check first: could it read each required output back from the workspace? A valid plan alone was not enough. That distinction matters for engineering work: a readable file is necessary to verify a calculation, but neither file presence nor a numerical residual can certify the deliverable on its own.

## 3. Cross-Model Generalizability

The comparison held the harness, 29 task IDs, 30-turn budget, 16K model context, and single T4 fixed while changing the solver. The official kit ran the graders, with rubric and checks-judge requests configured to go to the same local, vision-capable **Qwen2.5-VL 7B (Q4_K_M)** for both solvers. This is a proxy for the leaderboard's Claude Opus 5.5 judge, not the official judge. Shared model-family bias is possible.

| Local solver | Dev mean (0–1) | Measured | Harness exits | Unmeasured |
| --- | ---: | ---: | ---: | ---: |
| Qwen2.5 7B (Q4_K_M) | 0.002028 | 26/29 | 23 | 3 |
| Llama 3.1 8B (Q4_K_M) | 0.000000 | 27/29 | 26 | 2 |

All 29 tasks were attempted per solver, with no infrastructure exclusions. The local grader did not produce usable rewards for three Qwen and two Llama attempts despite retries. Those attempts contribute nothing to the numerator, and the denominator remains 29; they are not measured zeros. The only positive result was Qwen's partial score of 0.058824 on the seismic diaphragm task. A one-trial comparison with a single nonzero result is not enough to establish a solver ranking.

See [per-task scores, run configuration, and reproduction commands](../research/local-t4/). No local run is treated as a score for the Stage 2 target.

## 4. Efficiency & Scaling

The controller reserves closing turns and time and keeps the start, diagnostics, and tail when compressing large tool outputs. Figure 2 uses mean harness runtime on the 26 shared measured tasks as a compute-cost proxy: **178.7 s** for Qwen and **171.5 s** for Llama. It excludes image builds, judging, and retry time, and does not price tokens. Shorter runs may reflect earlier failures rather than higher efficiency. A single operating point per solver cannot identify a scaling plateau. A next experiment would sweep turn budgets for each solver while holding the judge and dataset revision fixed. No paid model or judge API was used.

## 5. Clarity & Visuals

Use Figure 1 as the proposed Media Gallery cover. Figures 2 and 3 come from the real local dev runs. Figure 3 separates missing measurements from measured zeros and shows observed outcomes, not inferred causes.

![Figure 1: Plan–Execute–Verify architecture](figures/fig1_architecture.png)

![Figure 2: Local dev score versus mean harness runtime](figures/fig2_score_vs_budget.png)

![Figure 3: Local dev task outcomes by discipline and solver](figures/fig3_failure_breakdown.png)

**Submission status:** The evaluator supplies the Stage 2 model key at no cost; no participant dev proxy was verified. This branch leaves `artifacts/` unpopulated and does not meet the Stage 1 pre-screen. The Markdown and figures are licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
