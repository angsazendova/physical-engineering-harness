**Commit SHA: [PENDING — replace with the 40-character public entry commit]**

**Project Links: [PENDING — add the public GitHub repository in Kaggle]**

# A plan is not a pass: verifying physical-engineering agent outputs

**Headline:** A model saying “done” is not evidence that its design file exists or its calculations balance. Our harness re-reads declared outputs and checks independent numerical constraints before reporting success. In a synthetic WebSocket test, it rejected a CSV containing a non-finite result instead of reporting success. This is a local control test, **not** a PLE dev score.

**Disclosure:** The dev dataset is gated. All 29-task scores, local judge results, real traces, controlled agent ablations, and model comparisons below remain pending. Synthetic fixtures and the mocked service are explicitly separate from PLE evaluation. The selected Stage 2 model is `google-cloud/gpt-oss-120b`; it has not been benchmarked for this entry.

## 1. Insight & failure analysis

Separate *transport success*, *file validity*, and *physical validity*. A successful tool result may describe only a write operation. A parseable drawing can still have overlaps, and rounded reaction forces can balance while moments do not. The harness uses those layers independently: a format gate catches malformed or non-finite outputs, while targeted residual and units checks catch some errors even when parsing succeeds.

**Synthetic result:** On 16 fixed fixtures (four disciplines × one clean control and one each of malformed-file, dimension, and physics defects), an accept-all classifier gets only the four controls right. Sequential checks for schema, dimensions, and residuals detect the three injected defect classes. This experiment is an implementation check with constructed cases; it cannot estimate real defect frequencies, accuracy, or causal benefit on PLE.

**[PENDING — replace with verified real evidence]** Compare the same model, judge, 29-task set, and budget with and without the closing verification stage. Report changes in mean score, token count, and completed deliverables. Trace one erroneous assumption, one case repaired by verification, and one verification idea that did not improve outcomes. Show concrete failure evidence rather than assigning causes from low scores.

## 2. Engineering reasoning

**Synthetic illustration:** A simply supported six-metre beam carrying a 12 kN load two metres from the left support should have 8 kN and 4 kN upward reactions: their sum matches the load, and the moment about the left support is 24 kN·m in both directions. A nominal pair of 7 kN and 5 kN would pass a force-only check but fails the moment check. A reviewer would additionally confirm the load case, support assumptions, members and serviceability against the actual drawings and governing requirements. A verified residual is not a design approval.

**[PENDING — real task walkthrough]** Select a dev task by ID. Explain the inputs, conventions, what a licensed engineer would verify, what the agent actually checked, and where it took shortcuts. Include safe evidence about solved constraints and file outputs without republishing gated inputs.

## 3. Cross-model generalizability

Keep the judge, task revision, tolerances, and budget fixed. Compare two locally hosted models, ideally from different families, with baseline and PEV variants; keep grading independent of the solver's claims.

| Model / variant | Dev mean (0–1) | Mean input/output tokens | Measured tasks |
|---|---:|---:|---:|
| [PENDING model A] / baseline and PEV | — | — | — / 29 |
| [PENDING model B] / baseline and PEV | — | — | — / 29 |

**[PENDING]** Identify which changes help both models, which help only one, and the accuracy–token tradeoff. Record dataset revision, weights/quantizations, inference settings, seeds, and local `JUDGE_MODEL`. Report the sponsored model separately from the actual dev model and judge; never describe the latter as official scores.

## 4. Efficiency & scaling

The controller reserves time and turns for final writes and repairs rather than waiting for a hard timeout. It reports provider token usage, and compacts oversized tool outputs while retaining the beginning, diagnostic lines, and the end. Figure 2 currently varies **synthetic verifier stages**, not LLM tokens or spend.

**[PENDING]** Sweep at least three measured budgets with a fixed judge. Replace the synthetic Figure 2 with mean dev score vs. measured runtime or tokens, identify any measured plateau, and estimate remaining headroom from unresolved cases. If there is no plateau in the measured range, say so. Report actual spend separately from benchmark cost.

## 5. Clarity & visuals

Use Figure 1 as the proposed Media Gallery cover and include the three figures in the Writeup itself. Figures 2 and 3 are placeholders generated from executable local fixtures; replace them with dev experiment data and describe task coverage honestly.

1. ![Figure 1: PEV architecture](docs/figures/fig1_architecture.png)
2. ![Figure 2: Synthetic score vs. verification budget](docs/figures/fig2_score_vs_budget.png)
3. ![Figure 3: Synthetic injected defect breakdown](docs/figures/fig3_failure_breakdown.png)

**[PENDING pre-submission]** Insert the public repo and SHA, verify the claims against the experiment outputs, commit only genuine kit-generated artifacts, and run both kit checks before submitting.

This Writeup and its figures are licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
