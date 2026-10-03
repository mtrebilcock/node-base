# node-base

Shared Docker base image for Matt's Node apps: `ghcr.io/mtrebilcock/node-base:24`.

- `node:24-alpine` + `libc6-compat openssl tini wget`, `NEXT_TELEMETRY_DISABLED=1`
- Built by GitHub Actions on push and every Sunday 01:00 Brisbane (security patches)
- Apps use it with `FROM ghcr.io/mtrebilcock/node-base:24` and rebuild weekly on Sunday 02:00 Brisbane
- Rollback: every build is also tagged `24-<commit sha>`

**To move all apps to a new Node major:** change the `FROM` line here, rename the
`:24` tags in the workflow, then update `FROM` in each app's Dockerfile.
