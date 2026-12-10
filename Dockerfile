# Shared base image for Matt's Node apps (logbook, qf-work-portal + roster-worker,
# wealth_tracker, project-dashboard and the other Node apps on the NAS).
#
# One place for the OS packages every app needs. The Node major is NODE_MAJOR in
# .github/workflows/build.yml, which passes it in here and also names the tags,
# so the image tag can't disagree with the Node inside it. Keep the ARG default
# below the same as the workflow (tests/test_config.py checks).
# Rebuilt weekly so Alpine/Node security patches land without code changes;
# each app's own weekly CI rebuild then picks the new base up.
#
# Public on purpose: it contains only stock Node + Alpine packages — no app
# code, secrets or config.
ARG NODE_MAJOR=24
FROM node:${NODE_MAJOR}-alpine

# libc6-compat + openssl: Prisma engines. wget: Docker HEALTHCHECKs.
# tini is installed but NOT set as the entrypoint here: each app's Dockerfile
# sets `ENTRYPOINT ["/sbin/tini", "--"]` (or its compose file `init: true`) so
# Node is not PID 1 and SIGTERM stops it cleanly. A new app must do the same.
RUN apk upgrade --no-cache \
 && apk add --no-cache libc6-compat openssl tini wget

ENV NEXT_TELEMETRY_DISABLED=1
