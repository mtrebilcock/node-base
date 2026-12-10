"""Checks on build.yml and the Dockerfile for the mistakes the Dec 2026 review found.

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


def publish_steps():
    return [s for s in STEPS if s.get("with", {}).get("push") in (True, "true")]


def test_only_main_publishes():
    pubs = publish_steps()
    assert pubs, "no publishing build step"
    for s in pubs:
        assert s.get("if") == "github.ref == 'refs/heads/main'", "publish must be gated on main"
    login = [s for s in STEPS if str(s.get("uses", "")).startswith("docker/login-action")]
    assert all(s.get("if") == "github.ref == 'refs/heads/main'" for s in login)


def test_rollback_tag_is_unique_per_build():
    for s in publish_steps():
        tags = [t.strip() for t in s["with"]["tags"].splitlines() if t.strip()]
        for t in tags:
            assert "github.sha" not in t, "sha tag is overwritten by every scheduled rebuild"
        assert any("steps.tags.outputs.stamp" in t for t in tags), "need a tag that is unique per build"
    stamp = [s for s in STEPS if s.get("id") == "tags"][0]["run"]
    assert "github.run_number" in stamp and "github.run_attempt" in stamp, \
        "a re-run keeps run_number, so the attempt is needed too"


def _keepalive():
    for name, j in JOBS.items():
        for s in j["steps"]:
            if "actions/workflows/build.yml/enable" in str(s.get("run", "")):
                return name, j, s
    raise AssertionError("no keepalive step")


def _run_keepalive(script, state):
    """Run the step with a fake gh on PATH; return the gh calls it made."""
    with tempfile.TemporaryDirectory() as d:
        log = pathlib.Path(d, "calls")
        gh = pathlib.Path(d, "gh")
        gh.write_text(
            "#!/bin/sh\n"
            f'echo "$*" >> "{log}"\n'
            f'case "$*" in *"--jq .state"*) echo "{state}";; esac\n'
        )
        gh.chmod(0o755)
        script = script.replace("${{ github.repository }}", "mtrebilcock/node-base")
        env = dict(os.environ, PATH=f"{d}:{os.environ['PATH']}")
        subprocess.run(["bash", "-e", "-c", script], env=env, check=True, capture_output=True)
        return log.read_text().splitlines() if log.exists() else []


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
    # Apps rebuild Sat 16:00 UTC. The base must be off the hour and at least 8 h earlier.
    cron = ON["schedule"][0]["cron"].split()
    minute, hour, dow = int(cron[0]), int(cron[1]), cron[4]
    assert dow == "6"
    assert minute != 0, "on-the-hour schedules are the ones GitHub delays most"
    assert 16 * 60 - (hour * 60 + minute) >= 8 * 60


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
        w = s.get("with", {})
        if str(s.get("uses", "")).startswith("docker/build-push-action"):
            assert w.get("build-args") == "NODE_MAJOR=${{ env.NODE_MAJOR }}"
            for t in [t.strip() for t in w["tags"].splitlines() if t.strip()]:
                assert not re.search(r":\d", t), f"hard-coded Node major in tag {t}"


def test_smoke_test_runs_before_publish():
    names = [s.get("name") for s in STEPS]
    smoke = names.index("Smoke test")
    first_pub = STEPS.index(publish_steps()[0])
    assert smoke < first_pub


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
