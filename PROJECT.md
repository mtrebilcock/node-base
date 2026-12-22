# node-base

**What:** the shared Docker base image every Node app on the NAS builds `FROM`:
`ghcr.io/mtrebilcock/node-base:24` (Node 24 Alpine + libc6-compat, openssl, tini, wget).
Public repo on purpose: stock Node and Alpine only, no app code or secrets.

**How it works:** `.github/workflows/build.yml` tests the workflow config, builds the
image, smoke-tests it, then (main only) pushes that same image as a unique rollback tag and
`:24`. Runs on push to main (not for notes), Friday 03:17 UTC (13:17 Brisbane), and by hand. The apps rebuild
Saturday 16:00 UTC (Sunday 02:00 Brisbane) and pick it up. Details in README.md.

**Gotchas**
- GitHub turns off scheduled workflows in public repos after 60 days without a commit.
  A keepalive job re-enables it on every main run. If `:24` stops moving, check the
  workflow state first (Actions tab).
- tini is installed but not the entrypoint. Each app's Dockerfile sets it.
- The Alpine package mirror is blocked in Claude cloud sessions, so the full image only
  builds in CI. `tests/test_config.py` runs anywhere with PyYAML.

## Current state
- 22 Dec 2026: Ultracode round 2. The published image is now the one that was smoke-tested; the weekly run moved to Friday (it had started 15 hours late, after the apps); notes no longer republish `:24`; pull requests are checked; a re-run can't bring back an old recipe; 15-minute limits; smoke test checks `libssl.so.3` for Prisma. `24-alpine` moves to new Alpine releases by itself (3.24 to 3.25 on 4 Dec): each app's own CI is the check on that.
- 19 Dec 2026: `.gitignore` for `.env` and `.DS_Store` (PR #2), merged, CI green. 15 Dec: Actions pinned to exact commits, Dependabot's first update merged (PR #1).
- 10 Dec 2026: Ultracode review. Weekly rebuild had been switched off by GitHub since 5 Dec (re-enabled, plus keepalive); unique rollback tags; only main publishes; schedule moved earlier; per-branch concurrency; config + smoke tests in CI.

### Matt to decide
- Trigger the app rebuilds straight after this one (repository_dispatch). Needs a
  fine-grained token saved as a secret here, so it's your call. Until then the
  36-hour gap between the two schedules does the job.
