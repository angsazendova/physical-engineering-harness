"""Render publication PNGs from local fixtures or official PLE results/artifacts."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from physeng_harness.verifiers import dimensions, inspect_file, relation, residual


INK, MUTED, GRID = "#132b43", "#4c657a", "#dce6ed"
COLORS = ("#177e89", "#df8230", "#a44d72", "#748ca2")
DOMAINS = ("Structural", "Civil", "Electrical", "Mechanical")
plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": INK, "axes.labelcolor": INK,
                     "xtick.color": INK, "ytick.color": INK, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": GRID, "figure.facecolor": "white"})


def synthetic():
    cases = {
        "Structural": lambda bad: residual([[1, 1], [0, 6]], [7, 5] if bad else [8, 4], [12, 24])["ok"],
        "Civil": lambda bad: relation("effective_stress", [250000, 90000], 340000 if bad else 160000)["ok"],
        "Electrical": lambda bad: residual([[1, -1, -1]], [5, 2, 2 if bad else 3], [0])["ok"],
        "Mechanical": lambda bad: relation("sensible_heat", [2, 4180, 5], 41.8 if bad else 41800)["ok"],
    }
    counts = Counter()
    modes = defaultdict(Counter)
    fixtures = (("Clean control", True), ("Malformed file", False), ("Unit mismatch", False), ("Physics residual", False))
    for domain, physics in cases.items():
        for defect, correct in fixtures:
            def schema():
                return inspect_file("candidate.csv", b"id,value\n1,NaN\n" if defect == "Malformed file" else b"id,value\n1,1\n")["ok"]

            def units():
                return dimensions("N/m**2", "m" if defect == "Unit mismatch" else "Pa")["ok"]

            verdict = True
            for budget, check in enumerate((None, schema, units, lambda: physics(defect == "Physics residual"))):
                try:
                    verdict = verdict and (check is None or check())
                except ValueError:
                    verdict = False
                counts[budget] += verdict == correct
            if not verdict and not correct:
                modes[domain][defect] += 1
    n = len(cases) * len(fixtures)
    return [(b, counts[b] / n) for b in range(4)], modes, n


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def ids_from(path):
    entries = yaml.safe_load(path.read_text(encoding="utf-8"))["tasks"]
    return {x["id"]: x["domain"].split()[0] for x in entries}


def trajectory_measurements(root, manifest):
    tokens = []
    calls = []
    for name in manifest:
        path = root / name / "trajectory.json"
        if not path.is_file():
            continue
        trajectory = read_json(path)
        metrics = trajectory.get("final_metrics") or {}
        a, b = metrics.get("total_prompt_tokens"), metrics.get("total_completion_tokens")
        if type(a) is int and type(b) is int:
            tokens.append(a + b)
        calls.append(sum(len(step.get("tool_calls") or []) for step in trajectory.get("steps", [])))
    return tokens, calls


def outcome_counts(rows, task_ids):
    modes = defaultdict(Counter)
    for task, discipline in task_ids.items():
        row = rows.get(task, {})
        reward = row.get("reward")
        ended = row.get("ended", "").lower()
        if not isinstance(reward, (int, float)):
            modes[discipline]["Unmeasured / missing"] += 1
        elif ended == "harness" or "error" in ended or "timeout" in ended:
            modes[discipline]["Error / timeout"] += 1
        elif reward == 0:
            modes[discipline]["Zero score"] += 1
        elif reward < 1:
            modes[discipline]["Partial score"] += 1
        else:
            modes[discipline]["Full score"] += 1
    return modes


def run_data(runs, task_ids):
    data = [(path, read_json(path)) for path in runs]
    judges = {record.get("judge_model") for _, record in data}
    if len(judges) != 1 or None in judges:
        raise ValueError("budget runs must use the same recorded judge")
    common = set(task_ids)
    timing = []
    breakdowns = []
    for path, record in data:
        rows = record.get("tasks", [])
        if len(rows) != len(task_ids) or {r["id"] for r in rows} != set(task_ids):
            raise ValueError(f"{path}: budget comparison requires the full dev task list")
        runtimes = {r["id"]: r["seconds"] for r in rows
                    if r["measured"] and type(r.get("seconds")) in (int, float)}
        common &= runtimes.keys()
        model = record["model"].removeprefix("openai-compatible/")
        timing.append((runtimes, float(record["score"]), model))
        outcomes = {r["id"]: {"reward": r["score"] if r["measured"] else None,
                              "ended": r["kind"]} for r in rows}
        breakdowns.append((model, outcome_counts(outcomes, task_ids)))
    points = [(sum(runtimes[task] for task in sorted(common)) / len(common), score, model)
              for runtimes, score, model in timing] if common else []
    xlabel = f"Mean harness runtime (s), {len(common)} shared measured tasks"
    return points, xlabel, breakdowns


def real_data(root, manifest, runs, task_ids):
    if runs:
        return run_data(runs, task_ids)
    modes = [("", outcome_counts(manifest, task_ids))]
    tokens, calls = trajectory_measurements(root, manifest)
    score = sum(manifest.get(task, {}).get("reward") or 0 for task in task_ids) / len(task_ids)
    if len(tokens) == len(task_ids):
        return [(sum(tokens) / len(tokens), score, "Committed run")], "Mean model tokens per task", modes
    if len(calls) == len(task_ids):
        return [(sum(calls) / len(calls), score, "Committed run")], "Mean protocol tool calls per task", modes
    return [], "No complete budget telemetry in committed trajectories", modes


def save(fig, directory, filename):
    fig.savefig(directory / filename, dpi=240, bbox_inches="tight", pad_inches=0.22)
    plt.close(fig)


def heading(fig, title, subtitle):
    fig.text(0.08, 0.96, title, fontsize=21, weight="bold", va="top")
    fig.text(0.08, 0.90, subtitle, fontsize=10.5, color=MUTED, va="top")


def architecture(directory):
    fig, ax = plt.subplots(figsize=(9.6, 4.8))
    fig.subplots_adjust(left=0.08, right=0.96, top=0.83, bottom=0.10)
    heading(fig, "01  |  Plan, execute, verify", "One model proposes actions; the task sandbox and deterministic checks supply evidence.")
    ax.set(xlim=(0, 12), ylim=(0, 6))
    ax.axis("off")

    def box(x, y, title, label, width=3.25):
        ax.add_patch(FancyBboxPatch((x, y), width, 1.28, boxstyle="round,pad=0.10",
                                    fc="#edf5f7", ec=COLORS[0], linewidth=1.2))
        ax.text(x + 0.18, y + 0.98, title, size=11, weight="bold")
        ax.text(x + 0.18, y + 0.57, label, size=9, color=MUTED, va="top", linespacing=1.3)

    def arrow(xy, end, bend=0):
        ax.add_patch(FancyArrowPatch(xy, end, arrowstyle="-|>", mutation_scale=13,
                                    color=MUTED, connectionstyle=f"arc3,rad={bend}", linewidth=1.2))

    box(0.15, 3.8, "1  Plan", "Task + file inventory\nDiscipline checklist")
    box(4.4, 3.8, "2  Execute", "Configured model + tools\nTask files and MCP apps")
    box(8.65, 3.8, "3  Verify", "Units, residuals, geometry\nRe-read final deliverables")
    arrow((3.52, 4.44), (4.26, 4.44))
    arrow((7.77, 4.44), (8.51, 4.44))
    arrow((10.2, 5.25), (5.95, 5.25), 0.21)
    ax.text(8.05, 5.8, "repair", color=MUTED, size=9, ha="center")
    box(2.15, 0.8, "Budget controller", "Tracks tokens + time\nReserves final-write turns", width=3.7)
    box(8.15, 0.8, "Terminal WebSocket frame", "Pass: done + summary\nFail: error + reason", width=3.75)
    arrow((5.02, 2.19), (5.83, 3.65))
    arrow((10.02, 3.66), (10.02, 2.25))
    save(fig, directory, "fig1_architecture.png")


def score_plot(directory, points, xlabel, subtitle, local):
    fig, ax = plt.subplots(figsize=(9.6, 4.8))
    fig.subplots_adjust(left=0.10, right=0.94, top=0.81, bottom=0.18)
    heading(fig, "02  |  Score vs. compute cost" if not local else "02  |  Score vs. verification budget", subtitle)
    series = defaultdict(list)
    for x, y, label in points:
        series[label].append((x, y))
    for i, (label, values) in enumerate(series.items()):
        x, y = zip(*sorted(values))
        if not local and len(values) == 1:
            label = f"{label} ({y[0]:.6f})"
        ax.plot(x, y, marker="o", color=COLORS[i % len(COLORS)], linewidth=2.5, label=label)
    if not points:
        ax.text(0.5, 0.48, "No comparable runtime or budget telemetry is available.",
                ha="center", va="center", transform=ax.transAxes, color=MUTED)
        ax.set_xticks([])
    if local:
        ax.set_xticks(range(4))
    if len(series) > 1:
        ax.legend(frameon=False)
    ax.set(xlabel=xlabel, ylabel="Correct classification fraction" if local else "Mean dev score (0–1)", ylim=(-0.02, 1.04))
    ax.grid(axis="y", color=GRID)
    save(fig, directory, "fig2_score_vs_budget.png")


def failure_plot(directory, breakdowns, subtitle, local):
    fig, axes = plt.subplots(ncols=len(breakdowns), figsize=(9.6, 4.8), sharex=True)
    fig.subplots_adjust(left=0.16, right=0.94, top=0.76, bottom=0.25, wspace=0.55)
    heading(fig, "03  |  Failure breakdown by discipline", subtitle)
    labels = ("Malformed file", "Unit mismatch", "Physics residual") if local else (
        "Unmeasured / missing", "Error / timeout", "Zero score", "Partial score", "Full score")
    axes = [axes] if len(breakdowns) == 1 else axes
    for ax, (model, modes) in zip(axes, breakdowns):
        left = [0] * len(DOMAINS)
        for i, label in enumerate(labels):
            values = [modes[domain][label] for domain in DOMAINS]
            ax.barh(DOMAINS, values, left=left, height=0.55, label=label,
                    color=(COLORS + ("#b8cad4",))[i])
            left = [a + b for a, b in zip(left, values)]
        ax.invert_yaxis()
        ax.xaxis.get_major_locator().set_params(integer=True)
        ax.set(title=model, xlabel="Detected injected defects" if local else "Tasks by outcome")
        ax.set_axisbelow(True)
        ax.grid(axis="x", color=GRID)
    handles, names = axes[0].get_legend_handles_labels()
    fig.legend(handles, names, loc="lower center", frameon=False, ncol=3, fontsize=9)
    save(fig, directory, "fig3_failure_breakdown.png")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--artifacts", type=Path, default=ROOT / "artifacts")
    ap.add_argument("--output", type=Path, default=ROOT / "docs/figures")
    ap.add_argument("--dev-set", type=Path, default=ROOT.parent / "ple-official/eval/dev_set.yaml")
    ap.add_argument("--run", type=Path, action="append", default=[], help="Full-run results.json; repeat for budget points.")
    args = ap.parse_args()
    manifest = args.artifacts / "manifest.json"
    local = not manifest.is_file() and not args.run
    if local:
        results, modes, n = synthetic()
        modes = [("", modes)]
        points = [(x, y, "Synthetic fixture classifier") for x, y in results]
        xlabel = "Verification stages enabled (0 = accept all)"
        subtitle = f"Local synthetic validation only • {n} fixed fixtures • not PLE dev scores"
        failure_subtitle = subtitle
    else:
        tasks = ids_from(args.dev_set)
        artifact_tasks = read_json(manifest)["tasks"] if not args.run and manifest.is_file() else {}
        points, xlabel, modes = real_data(args.artifacts, artifact_tasks, args.run, tasks)
        subtitle = f"PLE dev set • {len(tasks)} tasks • local evaluation, not Stage 2"
        failure_subtitle = subtitle + " • observed outcomes, not inferred causes"
    args.output.mkdir(parents=True, exist_ok=True)
    architecture(args.output)
    score_plot(args.output, points, xlabel, subtitle, local)
    failure_plot(args.output, modes, failure_subtitle, local)
    print(f"Wrote 3 PNGs under {args.output} ({'synthetic fixtures; no PLE scores' if local else 'PLE dev inputs'}).")


if __name__ == "__main__":
    main()
