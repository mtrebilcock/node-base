# Shared base image for Matt's Node apps (logbook, qf-work-portal + roster-worker,
# wealth_tracker, project_home_page, blairgowrie_booking).
#
# One place to set the Node major version and the OS packages every app needs.
# Rebuilt weekly so Alpine/Node security patches land without code changes;
# each app's own weekly CI rebuild then picks the new base up.
#
# Public on purpose: it contains only stock Node + Alpine packages — no app
# code, secrets or config.
FROM node:24-alpine

# libc6-compat + openssl: Prisma engines. tini: PID 1 / signal handling.
# wget: Docker HEALTHCHECKs (busybox wget is also fine, this is the full one).
RUN apk upgrade --no-cache \
 && apk add --no-cache libc6-compat openssl tini wget

ENV NEXT_TELEMETRY_DISABLED=1
