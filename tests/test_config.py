"""Checks on build.yml and the Dockerfile for the mistakes the Dec 2026 reviews found.

Run: python3 tests/test_config.py   (needs PyYAML)
"""
import os
import pathlib
import re
import subprocess
import sys
import tempfile

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
WF = yaml.safe_load((ROOT / ".github/workflows/build.yml").read_text())
DOCKERFILE = (ROOT / "Dockerfile").read_text()
JOBS = WF["jobs"]
STEPS = JOBS["build"]["steps"]
ON = WF.get("on", WF.get(True))  # PyYAML reads a bare `on:` key as True


ON_MAIN = "github.ref == 'refs/heads/main'"


def step(name):
    return [s for s in STEPS if s.get("name") == name][0]


def pushes(s):
    return "docker push" in str(s.get("run", "")) or s.get("with", {}).get("push") in (True, "true")


def test_only_main_publishes():
    pubs = [s for s in STEPS if pushes(s)]
    assert len(pubs) == 1, "exactly one publishing step"
    login = [s for s in STEPS if str(s.get("uses", "")).startswith("docker/login-action")]
    assert login
    for s in pubs + login:
        assert ON_MAIN in s["if"] and "||" not in s["if"], "publish must be gated on main"
        assert "steps.newest.outputs.publish == 'true'" in s["if"]


def test_publishes_the_image_that_was_smoke_tested():
    # A second build could pick up a newer upstream image that nothing has tested.
    builds = [s for s in STEPS if str(s.get("uses", "")).startswith("docker/build-push-action")]
    assert len(builds) == 1, "build once, then push that image"
    assert builds[0]["with"]["load"] is True and builds[0]["with"]["pull"] is True
    image = builds[0]["with"]["tags"]
    assert image in step("Smoke test")["run"]
    order = [STEPS.index(builds[0]), STEPS.index(step("Smoke test")), STEPS.index(step("Publish"))]
    assert order == sorted(order)
    with tempfile.TemporaryDirectory() as d:
        calls = _run_with_fake("docker", "", step("Publish")["run"], d, {
            "IMAGE": "ghcr.io/x/node-base", "NODE_MAJOR": "24", "STAMP": "20261222-r19.1"})
    assert calls == [
        f"tag {image} ghcr.io/x/node-base:24-20261222-r19.1",
        "push ghcr.io/x/node-base:24-20261222-r19.1",   # rollback tag first
        f"tag {image} ghcr.io/x/node-base:24",
        "push ghcr.io/x/node-base:24",
    ], calls


def test_rollback_tag_is_unique_per_build():
    assert "steps.tags.outputs.stamp" in step("Publish")["env"]["STAMP"]
    assert "sha" not in step("Publish")["run"].lower(), \
        "sha tag is overwritten by every scheduled rebuild"
    stamp = [s for s in STEPS if s.get("id") == "tags"][0]["run"]
    assert "github.run_number" in stamp and "github.run_attempt" in stamp, \
        "a re-run keeps run_number, so the attempt is needed too"


def test_old_recipe_is_not_published():
    """Run the real step in a real clone whose main has moved on."""
    guard = [s for s in STEPS if s.get("id") == "newest"][0]
    assert STEPS.index(guard) < STEPS.index(step("Publish"))
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null",
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t")

        def git(where, *args):
            subprocess.run(["git", "-C", where, *args], check=True, capture_output=True, env=env)

        origin, clone = f"{d}/origin", f"{d}/clone"
        pathlib.Path(origin, ".github/workflows").mkdir(parents=True)
        files = {"Dockerfile": "one", ".github/workflows/build.yml": "one", "README.md": "one"}

        def commit(**change):
            files.update(change)
            for name, text in files.items():
                pathlib.Path(origin, name).write_text(text)
            git(origin, "add", "-A")
            git(origin, "commit", "-qm", "x")

        def decision():
            out = pathlib.Path(d, "out")
            out.write_text("")
            subprocess.run(["bash", "-e", "-c", guard["run"]], cwd=clone, check=True,
                           capture_output=True, env=dict(env, GITHUB_OUTPUT=str(out)))
            return out.read_text().strip()

        git(d, "init", "-q", "-b", "main", origin)
        commit()
        git(d, "clone", "-q", origin, clone)
        assert decision() == "publish=true", "same commit"
        commit(**{"README.md": "two"})
        assert decision() == "publish=true", "a notes-only commit must not block a build"
        commit(Dockerfile="two")
        assert decision() == "publish=false", "main has a newer Dockerfile"


def _run_with_fake(name, extra, script, d, env):
    """Run a step with a fake `name` command on PATH; return the calls it made."""
    log = pathlib.Path(d, "calls")
    fake = pathlib.Path(d, name)
    fake.write_text("#!/bin/sh\n" f'echo "$*" >> "{log}"\n' + extra)
    fake.chmod(0o755)
    env = dict(os.environ, PATH=f"{d}:{os.environ['PATH']}", **env)
    subprocess.run(["bash", "-e", "-c", script], env=env, check=True, capture_output=True)
    return log.read_text().splitlines() if log.exists() else []


def _keepalive():
    for name, j in JOBS.items():
        for s in j["steps"]:
            if "actions/workflows/build.yml/enable" in str(s.get("run", "")):
                return name, j, s
    raise AssertionError("no keepalive step")


def _run_keepalive(script, state):
    with tempfile.TemporaryDirectory() as d:
        return _run_with_fake(
            "gh", f'case "$*" in *"--jq .state"*) echo "{state}";; esac\n',
            script.replace("${{ github.repository }}", "mtrebilcock/node-base"), d, {})


def test_keepalive_reenables_workflow():
    # Its own job, with no `needs`, so a failed build can't skip it.
    name, job, step = _keepalive()
    assert name != "build" and "needs" not in job
    assert job.get("if") == "github.ref == 'refs/heads/main'"
    assert job["permissions"] == {"actions": "write"}
    for other, j in JOBS.items():
        if other != name:
            perms = j.get("permissions")
            assert isinstance(perms, dict), f"{other} needs an explicit permissions map"
            assert "actions" not in perms, f"{other} should not get actions: write"
    # Behaviour: re-enable unless Matt switched it off by hand.
    for state, should_enable in [("active", True), ("disabled_inactivity", True),
                                 ("disabled_manually", False)]:
        calls = _run_keepalive(step["run"], state)
        enabled = any(c.startswith("api -X PUT") and c.endswith("/enable") for c in calls)
        assert enabled == should_enable, f"state {state}: enable called={enabled}"


def test_schedule_well_before_app_rebuilds():
    # Apps rebuild Sat 16:00 UTC. GitHub ran this one 15 h late on 12 Dec 2026, so the base
    # needs more than a day's head start, off the hour (on-the-hour runs are delayed most).
    minute, hour, _, _, dow = ON["schedule"][0]["cron"].split()
    assert int(minute) != 0
    start = int(dow) * 24 + int(hour) + int(minute) / 60
    assert 24 < 6 * 24 + 16 - start < 48


def test_notes_do_not_republish_the_image():
    # Each publish is a new digest: every app loses its build cache and the NAS re-downloads.
    ignored = ON["push"]["paths-ignore"]
    assert "**.md" in ignored and ".gitignore" in ignored
    for path in ("Dockerfile", ".github/workflows/build.yml", "tests/smoke.sh"):
        assert path not in ignored


def test_pull_requests_are_checked_without_the_right_to_publish():
    assert "pull_request" in ON
    assert JOBS["build"]["if"] == "github.event_name != 'pull_request'"
    trial = JOBS["try-image"]
    assert trial["if"] == "github.event_name == 'pull_request'"
    assert trial["permissions"] == {"contents": "read"}
    assert not any(pushes(s) for s in trial["steps"])
    assert step("Build") in trial["steps"] and step("Smoke test") in trial["steps"]
    writers = [n for n, j in JOBS.items() if j["permissions"].get("packages") == "write"]
    assert writers == ["build"]


def test_no_job_can_hang_for_hours():
    for name, j in JOBS.items():
        assert j.get("timeout-minutes", 360) <= 15, f"{name} has no short timeout"


def test_no_build_record_artifacts():
    assert WF["env"].get("DOCKER_BUILD_RECORD_UPLOAD") in (False, "false")


def test_runs_one_at_a_time():
    c = WF.get("concurrency")
    assert c and c.get("cancel-in-progress") is False
    # Per branch: a test run elsewhere must not replace a pending main run.
    assert "github.ref" in c["group"]


def test_config_tests_run_without_write_token():
    test = JOBS["test"]
    assert test["permissions"] == {"contents": "read"}
    needs = JOBS["build"].get("needs", [])
    assert "test" in ([needs] if isinstance(needs, str) else needs)
    assert WF.get("permissions") == {}
    run = " ".join(str(s.get("run", "")) for s in test["steps"])
    assert "pyyaml==" in run, "pin PyYAML"
    assert "test_config.py" not in " ".join(str(s.get("run", "")) for s in STEPS)


def test_node_major_set_in_one_place():
    major = str(WF["env"]["NODE_MAJOR"])
    assert re.search(r"^ARG NODE_MAJOR=" + major + r"$", DOCKERFILE, re.M)
    assert "FROM node:${NODE_MAJOR}-alpine" in DOCKERFILE
    for s in STEPS:
        if str(s.get("uses", "")).startswith("docker/build-push-action"):
            assert s["with"].get("build-args") == "NODE_MAJOR=${{ env.NODE_MAJOR }}"
    assert not re.search(r":\d", step("Publish")["run"]), "hard-coded Node major in a tag"


def test_smoke_test_checks_the_library_prisma_loads():
    assert "test -e /usr/lib/libssl.so.3" in (ROOT / "tests/smoke.sh").read_text()


if __name__ == "__main__":
    failed = 0
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for name, fn in tests:
        try:
            fn()
            print(f"ok   {name}")
        except Exception as e:  # noqa: BLE001 - any error is a failed check
            failed += 1
            print(f"FAIL {name}: {type(e).__name__} {e}")
    print(f"{len(tests) - failed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
