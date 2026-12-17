import json

import pytest

from scripts import generate_figures
from scripts.generate_figures import run_data


TASKS = {"task-a": "Civil", "task-b": "Mechanical"}


def run_file(tmp_path, model, judge, score, *rows):
    path = tmp_path / f"{model}.json"
    path.write_text(json.dumps({
        "model": f"openai-compatible/{model}",
        "judge_model": judge,
        "score": score,
        "tasks": [
            {"id": task, "seconds": seconds, "score": result,
             "measured": measured, "kind": kind}
            for task, (seconds, result, measured, kind) in zip(TASKS, rows)
        ],
    }), encoding="utf-8")
    return path


def test_comparison_uses_shared_timings_and_both_outcome_breakdowns(tmp_path):
    first = run_file(tmp_path, "model-a", "judge", 0.25,
                     (10, 0.5, True, "ok"), (None, 0, False, "image"))
    second = run_file(tmp_path, "model-b", "judge", 0.5,
                      (20, 0, True, "harness"), (60, 1, True, "ok"))

    points, xlabel, breakdowns = run_data([first, second], TASKS)

    assert points == [(10, 0.25, "model-a"), (20, 0.5, "model-b")]
    assert "1 shared measured tasks" in xlabel
    assert breakdowns[0][1]["Civil"] == {"Partial score": 1}
    assert breakdowns[0][1]["Mechanical"] == {"Unmeasured / missing": 1}
    assert breakdowns[1][1]["Civil"] == {"Error / timeout": 1}
    assert breakdowns[1][1]["Mechanical"] == {"Full score": 1}


def test_comparison_refuses_different_judges(tmp_path):
    first = run_file(tmp_path, "model-a", "judge-a", 0)
    second = run_file(tmp_path, "model-b", "judge-b", 0)

    with pytest.raises(ValueError, match="same recorded judge"):
        run_data([first, second], TASKS)


def test_score_plot_reports_near_zero_scores_in_legend(tmp_path, monkeypatch):
    def check_legend(fig, directory, filename):
        assert fig.axes[0].get_legend_handles_labels()[1] == [
            "model-a (0.002028)", "model-b (0.000000)",
        ]
        generate_figures.plt.close(fig)

    monkeypatch.setattr(generate_figures, "save", check_legend)
    generate_figures.score_plot(tmp_path, [(179, 0.002028, "model-a"), (171, 0, "model-b")],
                                "Runtime", "Local results", local=False)
