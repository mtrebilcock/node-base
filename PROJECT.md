# node-base

**What:** the shared Docker base image every Node app on the NAS builds `FROM`:
`ghcr.io/mtrebilcock/node-base:24` (Node 24 Alpine + libc6-compat, openssl, tini, wget).
Public repo on purpose: stock Node and Alpine only, no app code or secrets.

**How it works:** `.github/workflows/build.yml` tests the workflow config, builds the
image, smoke-tests it, then (main only) pushes `:24` and a unique rollback tag. Runs on
push to main, Saturday 03:17 UTC (13:17 Brisbane), and by hand. The apps rebuild
Saturday 16:00 UTC (Sunday 02:00 Brisbane) and pick it up. Details in README.md.

**Gotchas**
- GitHub turns off scheduled workflows in public repos after 60 days without a commit.
  A keepalive job re-enables it on every main run. If `:24` stops moving, check the
  workflow state first (Actions tab).
- tini is installed but not the entrypoint. Each app's Dockerfile sets it.
- The Alpine package mirror is blocked in Claude cloud sessions, so the full image only
  builds in CI. `tests/test_config.py` runs anywhere with PyYAML.

## Current state
- 19 Dec 2026: `.gitignore` for `.env` and `.DS_Store` (PR #2), merged, CI green. 15 Dec: Actions pinned to exact commits, Dependabot's first update merged (PR #1).
- 10 Dec 2026: Ultracode review. Weekly rebuild had been switched off by GitHub since 5 Dec (re-enabled, plus keepalive); unique rollback tags; only main publishes; schedule moved earlier; per-branch concurrency; config + smoke tests in CI.

### Matt to decide
- Trigger the app rebuilds straight after this one (repository_dispatch). Needs a
  fine-grained token saved as a secret here, so it's your call. Until then the
  13-hour gap between the two schedules does the job.
