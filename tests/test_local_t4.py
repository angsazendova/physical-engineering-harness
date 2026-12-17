import json
from pathlib import Path
import runpy
import subprocess
import sys
from types import SimpleNamespace

import pytest


RESEARCH = Path(__file__).resolve().parents[1] / "research/local-t4"


def test_documented_reruns_use_fresh_results(tmp_path):
    kit = tmp_path / "ple"
    kit.mkdir()
    research = tmp_path / "physical-engineering-harness/research/local-t4"
    research.mkdir(parents=True)
    (research / "batch-plan.json").write_text(json.dumps([["task-a"]]))
    stale = kit / "runs/t4-batched/batch-01/qwen"
    stale.mkdir(parents=True)
    (stale / "results.json").write_text('{"tasks":[{"measured":true}]}')
    readme = (RESEARCH / "README.md").read_text()
    loop = readme[readme.index("research=../"):].split("```", 1)[0]
    commands = """
docker() { :; }
uv() {
  while [[ $1 != --out ]]; do shift; done
  [[ ! -e $2 ]] || return 1
  mkdir -p "$2"
  printf '{"tasks":[{"measured":false,"kind":"grader failed"}]}' > "$2/results.json"
  printf '%s\\n' "$2" >> attempts
  return 1
}
"""
    for _ in range(2):
        subprocess.run(["bash", "-c", commands + loop], cwd=kit, check=True)

    paths = [Path(path) for path in (kit / "attempts").read_text().splitlines()]
    assert len(set(paths)) == 4
    roots = [path.parent.parent for path in paths]
    assert roots[0] == roots[1] and roots[2] == roots[3] and roots[0] != roots[2]


@pytest.mark.parametrize(("driver", "output"), [
    ("docker", "--output=type=image,store=true,unpack=false"),
    ("docker-container", "--load"),
])
def test_task_image_exporter_loads_into_the_local_engine(tmp_path, monkeypatch, driver, output):
    monkeypatch.setitem(sys.modules, "eval", SimpleNamespace(run=SimpleNamespace(LOCAL_BUILD_SEC=60)))
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setattr(subprocess, "check_output", lambda *args, **kwargs: f"Name: test\nDriver: {driver}\n")
    calls = []
    tag = "test:image"

    def docker_run(args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 1 if len(calls) == 1 else 0)

    monkeypatch.setattr(subprocess, "run", docker_run)
    build = runpy.run_path(str(RESEARCH / "run_reusing_task_image.py"))["build_without_eager_unpack"]
    assert build(tmp_path, tmp_path, tag) == tag
    assert calls[:3] == [
        ["docker", "image", "inspect", tag],
        ["docker", "buildx", "build", "-t", tag, output, str(tmp_path)],
        ["docker", "image", "inspect", tag],
    ]
