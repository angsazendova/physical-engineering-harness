import json
from pathlib import Path
import subprocess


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
