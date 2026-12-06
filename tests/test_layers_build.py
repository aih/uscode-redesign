"""deploy/layers-build.sh: a set built on the box, copied to S3 and staged (ADR-0105).

The script runs against stand-ins for `docker` and `aws` on PATH. The `docker`
stand-in answers `python -m provenance run` with the exit status the test gives
it and `publish` by writing the record the real command writes. Staging is the
real `deploy/layers-sync.sh`, reading a set the test wrote with the publisher.
"""

import json
import os
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

from provenance import publish
from storage.layers import DirectoryLayers

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "deploy" / "layers-build.sh"
GOLDEN = REPO_ROOT / "tests" / "fixtures" / "layers" / "t20-s1681.layer.json"
SET = "t20-ch38"

DOCKER = textwrap.dedent(
    """\
    #!/usr/bin/env bash
    args="$*"
    work=""
    for arg in "$@"; do
      case "$arg" in *:/work) work="${arg%:/work}" ;; esac
    done
    case "$args" in
      *"python -m provenance run "*)
        echo "run ${args#*python -m provenance run } key=${LAYERS_ANTHROPIC_API_KEY:+passed}" >> "$CALLS"
        exit "${EXIT_RUN:-0}"
        ;;
      *"python -m provenance publish "*)
        echo "publish ${args#*python -m provenance publish }" >> "$CALLS"
        [[ "${EXIT_PUBLISH:-0}" == 0 ]] || exit "$EXIT_PUBLISH"
        id="${args##*--set }"
        mkdir -p "$work/sets/$id" "$work/publish/objects" "$work/publish/sets/$id" "$work/model"
        echo '{"manifest": "sets/'"$id"'/manifest.json.gz"}' > "$work/sets/$id/published.json"
        ;;
    esac
    exit 0
    """
)

AWS = textwrap.dedent(
    """\
    #!/usr/bin/env bash
    echo "aws $*" >> "$CALLS"
    exit "${EXIT_AWS:-0}"
    """
)


@pytest.fixture
def box(tmp_path):
    if shutil.which("flock") is None:
        pytest.skip("flock is not installed")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(DOCKER)
    (bin_dir / "aws").write_text(AWS)
    for tool in bin_dir.iterdir():
        tool.chmod(0o755)
    calls = tmp_path / "calls"
    calls.touch()
    env_file = tmp_path / "env"
    env_file.write_text('LAYERS_ANTHROPIC_API_KEY="a-key"\n')
    # What S3 holds once the set is copied there: the staging step reads it.
    source = tmp_path / "s3"
    publish.write_set(source, SET, "Chapter 38", [json.loads(GOLDEN.read_text(encoding="utf-8"))], {"sections": 1})

    def run(*args: str, **exits: int) -> tuple[int, list[str], str]:
        env = {
            **{key: value for key, value in os.environ.items() if key != "LAYERS_ANTHROPIC_API_KEY"},
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "DATA_ROOT": str(tmp_path / "data"),
            "USC_MIRROR_BUCKET": "a-bucket",
            "LAYERS_ENV_FILE": str(env_file),
            "LAYERS_SOURCE": str(source),
            "CALLS": str(calls),
            **{f"EXIT_{name.upper()}": str(code) for name, code in exits.items()},
        }
        before = len(calls.read_text().splitlines())
        done = subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True, timeout=60)
        return done.returncode, calls.read_text().splitlines()[before:], done.stdout + done.stderr

    run.state = tmp_path / "data" / "layers-build" / "state"
    run.layers = tmp_path / "data" / "layers"
    run.env_file = env_file
    return run


def test_a_run_that_is_waiting_leaves_the_build_open_and_copies_nothing(box):
    code, calls, out = box(SET, run=75)

    assert code == 0
    assert calls == [f"run --set {SET} --wait 1200 --count-stored --refresh key=passed"]
    assert "waiting for its batch" in out
    marker = (box.state / "building" / SET).read_text()
    assert "collected=yes" in marker and "failures=0" in marker
    assert not (box.state / "built" / SET).exists()


def test_the_next_run_continues_it_and_a_built_set_is_copied_and_staged(box):
    box(SET, run=75)

    code, calls, out = box("--resume")

    assert code == 0
    # The sections were read when the build started: this run reads the cache.
    assert calls[0] == f"run --set {SET} --wait 1200 --count-stored key=passed"
    assert calls[1] == f"publish --set {SET}"
    assert [call.split(" --")[0] for call in calls[2:]] == [
        f"aws s3 sync {box.state.parent}/run/publish/objects s3://a-bucket/usc/layers/v1/objects",
        f"aws s3 cp {box.state.parent}/run/publish/sets/{SET} s3://a-bucket/usc/layers/v1/sets/{SET}",
        f"aws s3 sync {box.state.parent}/run/model s3://a-bucket/usc/layers/v1/model",
    ]
    assert "--exclude open/*" in calls[4]
    assert f"{SET}: built and staged" in out
    assert not (box.state / "building" / SET).exists()
    assert json.loads((box.state / "built" / SET).read_text()) == {"manifest": f"sets/{SET}/manifest.json.gz"}
    # Staged: served to a request that names the set, with the report of its
    # build, and not live.
    layers = DirectoryLayers(box.layers)
    assert [(info.id, info.live, info.report) for info in layers.sets() if info.id == SET] == [(SET, False, True)]
    assert all(entry["id"] != SET for entry in json.loads((box.layers / "live.json").read_text())["sets"])

    # With no build open, the cron run does nothing at all.
    assert box("--resume") == (0, [], "")


def test_a_build_that_fails_three_times_is_stopped_until_it_is_started_by_name(box):
    for attempt in (1, 2):
        code, calls, out = box(SET, run=1)
        assert code == 1 and f"{attempt} of 3" in out
        assert "--refresh" in calls[0]
    code, _, out = box("--resume", run=1)
    assert code == 1 and "stopped after 3 failures (run exited 1)" in out
    assert (box.state / "stopped" / SET).exists() and not (box.state / "building" / SET).exists()
    assert box("--resume") == (0, [], "")

    code, calls, _ = box(SET)
    assert code == 0 and calls[1] == f"publish --set {SET}"
    assert not (box.state / "stopped" / SET).exists()


def test_a_copy_that_fails_leaves_the_build_open(box):
    code, calls, out = box(SET, aws=1)

    assert code == 1 and "copy to S3 failed" in out
    assert (box.state / "building" / SET).exists()
    assert not any("layers-sync" in call for call in calls)
    assert not (box.layers / "sets" / SET).exists()


def test_without_the_key_nothing_is_run(box):
    box.env_file.write_text("")

    code, calls, out = box(SET)

    assert code == 1 and calls == []
    assert "LAYERS_ANTHROPIC_API_KEY is not set" in out


def test_a_set_with_no_descriptor_is_refused(box):
    code, calls, out = box("no-such-set")

    assert code == 2 and calls == []
    assert "no set descriptor provenance/sets/no-such-set.json" in out


def test_a_published_set_is_not_built_again_under_its_id(box):
    code, calls, out = box("demo-hand")

    assert code == 2 and calls == []
    assert "demo-hand is published: build its sections under another set id" in out


def test_status_lists_the_builds(box):
    box(SET, run=75)

    code, calls, out = box("--status")

    assert code == 0 and calls == []
    assert out.startswith(f"building  {SET}  started=")


def test_the_cron_file_continues_builds_every_thirty_minutes():
    crons = (REPO_ROOT / "deploy" / "install-crons.sh").read_text()

    line = next(line for line in crons.splitlines() if "layers-build.sh" in line and not line.startswith("#"))
    assert line.startswith("7,37 * * * * root ")
    assert "sudo -u ec2-user bash deploy/layers-build.sh --resume" in line
