"""Run the pinned PLE kit without building the same task image twice."""

import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path.cwd()))
from eval import run


def build_without_eager_unpack(task, env_dir, tag):
    inspected = subprocess.run(["docker", "image", "inspect", tag], capture_output=True)
    if inspected.returncode == 0:
        return tag
    builder = subprocess.check_output(["docker", "buildx", "inspect"], text=True)
    output = ("--output=type=image,store=true,unpack=false"
              if any(line.split() == ["Driver:", "docker"] for line in builder.splitlines())
              else "--load")
    result = subprocess.run(
        ["docker", "buildx", "build", "-t", tag, output, str(env_dir)],
        env={**os.environ, "DOCKER_BUILDKIT": "1"},
        timeout=run.LOCAL_BUILD_SEC,
    )
    if result.returncode != 0:
        raise run.ImageNotBuilt(task.name, f"its image build exited {result.returncode}")
    subprocess.run(["docker", "image", "inspect", tag], stdout=subprocess.DEVNULL, check=True)
    subprocess.run(["docker", "builder", "prune", "-af"], check=True)
    return tag


def main():
    stage_tasks = run.stage_tasks

    def stage_with_image(found, dest, judge_host, unbuilt=None):
        staged = stage_tasks(found, dest, judge_host, unbuilt)
        for task in staged.values():
            config = run.task_toml(task)
            if (config.get("metadata") or {}).get("verifier_image") != "task":
                continue
            if (config.get("environment") or {}).get("docker_image"):
                continue
            if (task / "environment/docker-compose.yaml").exists():
                continue
            tag = run.task_image(task)
            path = task / "task.toml"
            updated = run.with_setting(path.read_text(encoding="utf-8"), "environment",
                                       "docker_image", json.dumps(tag))
            path.write_text(updated, encoding="utf-8")
            if run.task_toml(task)["environment"]["docker_image"] != tag:
                raise ValueError("Staged task did not receive its original image")
        return staged

    run.stage_tasks = stage_with_image
    if os.environ.get("PLE_DEFER_IMAGE_UNPACK") == "1":
        run._built = build_without_eager_unpack
    return run.main()


if __name__ == "__main__":
    raise SystemExit(main())
