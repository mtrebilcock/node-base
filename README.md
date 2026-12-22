# node-base

Shared Docker base image for Matt's Node apps: `ghcr.io/mtrebilcock/node-base:24`.

- `node:24-alpine` + `libc6-compat openssl tini wget`, `NEXT_TELEMETRY_DISABLED=1`
- Built by GitHub Actions on push to main and every Friday 13:17 Brisbane (security
  patches), more than a day before the apps rebuild on Sunday 02:00 Brisbane. Commits
  that only touch notes don't rebuild it
- Each build is checked first (`tests/test_config.py` for the workflow, `tests/smoke.sh`
  for the image) and only `main` publishes, pushing the same image that was tested. Pull
  requests and manual runs on another branch test only
- tini is installed but not the entrypoint: each app sets `ENTRYPOINT ["/sbin/tini", "--"]`
  or `init: true` itself
- The workflow re-enables itself on every main run (its own job, so a failed build doesn't
  skip it), because GitHub switches off scheduled
  workflows in public repos after 60 days without a commit
- Rollback: every build is also tagged `24-<UTC date>-r<run number>.<attempt>`, for
  example `24-20261212-r13.1` (unique per build).
  Pin an app's `FROM` to one of those to go back to that week's image

**To move all apps to a new Node major:**
1. Change `NODE_MAJOR` at the top of `.github/workflows/build.yml` (and the `ARG NODE_MAJOR`
   default in the Dockerfile to match). The tags follow it, so `:24` stops being rebuilt
   and the new `:<major>` starts.
2. In each app: change `FROM ghcr.io/mtrebilcock/node-base:24` to the new tag, AND the
   `node-version` in its CI `actions/setup-node` step, so tests run on the same Node.
3. Until every app has moved, apps still on `:24` get no more patches. Move them all in
   the same week, or temporarily build both majors.
